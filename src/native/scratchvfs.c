/*
 * scratchvfs: where the temporary SQLite databases of the platform keep their files (DAT-08).
 *
 * SQLite chooses the folder of its nameless temporary files (sort files, temporary tables and indexes) once per
 * process. A temporary database of app/platform/scratch.py must keep them in its own place, beside itself, and no
 * file of that place may eat into the space the place keeps free. Only a VFS decides this for one connection, so
 * this extension makes one per place:
 *
 *     SELECT scratch_vfs(folder, keep_bytes, keep_share)
 *
 * registers, once per process and arguments, a VFS on top of "unix" and returns its name for the URI of a
 * connection (`file:...?vfs=<name>`). Its files are those of "unix" with two differences:
 *
 *   - A nameless temporary file is made as `<folder>/etilqs_<16 hex digits>` and deleted at once, as "unix" does
 *     in the folder it chose for the process.
 *   - A write that makes a file larger is refused with SQLITE_FULL ("database or disk is full") when the file
 *     system of the folder would keep less than max(keep_bytes, keep_share * its size) free. The free space is
 *     measured again after each MiB a file grows, and before "unix" reserves the space SQLite announces for a file
 *     with a chunk size (a sort file), so every file of the place, in every process, stops at the line, give or
 *     take a MiB for each file that grows at the same time.
 *
 *     SELECT scratch_full_writes(name)
 *
 * counts the writes to files of the VFS `name` that ended with SQLITE_FULL in this process, at the line or on a
 * full disk: an error "database or disk is full" came from the place when this count grew meanwhile.
 *
 * The VFSes live as long as the process: the library stays loaded (SQLITE_OK_LOAD_PERMANENTLY) after the
 * connection that loaded it closes, and SQLite keeps calling into it.
 */
#include <sqlite3ext.h>
SQLITE_EXTENSION_INIT1

#include <pthread.h>
#include <string.h>
#include <sys/statvfs.h>
#include <sys/types.h>
#include <unistd.h>

/* SQLite's own prefix of temporary files, so that they look the same wherever they lie. */
#define PREFIX "etilqs_"
/* What a temporary name adds to its folder: "/", the prefix, 16 hex digits and two zeros at the end. */
#define NAME_TAIL (1 + (int)(sizeof PREFIX - 1) + 16 + 2)
/* How far a file grows before the free space is measured again. */
#define STEP ((sqlite3_int64)1 << 20)
/* How often a temporary name is drawn before giving up, as "unix" does. */
#define TRIES 11

typedef struct Scratch Scratch;
struct Scratch {
  sqlite3_vfs vfs;            /* first: SQLite passes its address to every method */
  sqlite3_vfs *base;          /* "unix", which does the work */
  sqlite3_int64 keepBytes;    /* the line: max(keepBytes, keepShare * size of the file system) stays free */
  double keepShare;
  char *folder;               /* where the nameless temporary files go */
  sqlite3_int64 fullWrites;   /* writes of its files that ended with SQLITE_FULL; read and added atomically */
  Scratch *next;              /* every VFS this process made */
  char name[32];              /* "aquarium-scratch-<n>" */
};

typedef struct ScratchFile ScratchFile;
struct ScratchFile {
  sqlite3_file file;          /* first: SQLite's handle, its methods `methods` once open */
  sqlite3_io_methods methods; /* those of the "unix" file, each forwarding to it */
  Scratch *scratch;
  sqlite3_file *real;         /* the "unix" file, behind this struct in the same allocation */
  sqlite3_int64 size;         /* how far the file reaches */
  sqlite3_int64 allowed;      /* how far it may reach before the free space is measured again */
  int chunked;                /* whether it has a chunk size: then "unix" reserves the space of a SIZE_HINT */
};

/* The "unix" file starts here, aligned for it; behind it lies the buffer of a temporary name. */
#define HEAD ((int)((sizeof(ScratchFile) + 7) & ~(size_t)7))
#define BASE(v) (((Scratch *)(v))->base)
#define REAL(f) (((ScratchFile *)(f))->real)

static pthread_mutex_t registry = PTHREAD_MUTEX_INITIALIZER;
static Scratch *registered;
static int made;
static pid_t randomFor;

/* Whether the file may reach `end`; measures the free space when it passes what was allowed. */
static int mayReach(ScratchFile *p, sqlite3_int64 end) {
  struct statvfs fs;
  sqlite3_int64 unit, total, keep, left, grow;
  if (end <= p->allowed) return SQLITE_OK;
  if (statvfs(p->scratch->folder, &fs) != 0) return SQLITE_IOERR_FSTAT;
  unit = fs.f_frsize ? (sqlite3_int64)fs.f_frsize : (sqlite3_int64)fs.f_bsize;
  total = (sqlite3_int64)fs.f_blocks * unit;
  keep = (sqlite3_int64)(p->scratch->keepShare * (double)total);
  if (keep < p->scratch->keepBytes) keep = p->scratch->keepBytes;
  left = (sqlite3_int64)fs.f_bavail * unit - keep; /* what the files of the place may still add */
  grow = end - p->size;
  if (grow > left) return SQLITE_FULL;
  p->allowed = p->size + (grow > STEP ? grow : (left < STEP ? left : STEP));
  return SQLITE_OK;
}

/* "<folder>/etilqs_<16 hex digits>" of a file that does not exist, ended by two zeros as SQLite's own names are. */
static int tempName(Scratch *s, char *path) {
  int size = s->base->mxPathname + 2;
  int tries, exists, rc;
  pid_t pid = getpid();
  if (randomFor != pid) { /* a child after fork: not the parent's next numbers (harmless if two threads race) */
    randomFor = pid;
    sqlite3_randomness(0, 0);
  }
  for (tries = 0; tries < TRIES; tries++) {
    sqlite3_uint64 random;
    sqlite3_randomness(sizeof random, &random);
    path[size - 2] = 0;
    sqlite3_snprintf(size, path, "%s/" PREFIX "%016llx%c", s->folder, random, 0);
    if (path[size - 2] != 0) return SQLITE_CANTOPEN; /* cut short; the length of the folder was checked */
    rc = s->base->xAccess(s->base, path, SQLITE_ACCESS_EXISTS, &exists);
    if (rc != SQLITE_OK) return rc;
    if (!exists) return SQLITE_OK;
  }
  return SQLITE_CANTOPEN;
}

/* The methods of an open file: those of "unix", with the line on growing writes. */

static int fileClose(sqlite3_file *f) { return REAL(f)->pMethods->xClose(REAL(f)); }

static int fileRead(sqlite3_file *f, void *buffer, int amount, sqlite3_int64 offset) {
  return REAL(f)->pMethods->xRead(REAL(f), buffer, amount, offset);
}

static int fileWrite(sqlite3_file *f, const void *buffer, int amount, sqlite3_int64 offset) {
  ScratchFile *p = (ScratchFile *)f;
  sqlite3_int64 end = offset + amount;
  int rc = mayReach(p, end);
  if (rc == SQLITE_OK) rc = p->real->pMethods->xWrite(p->real, buffer, amount, offset);
  if (rc == SQLITE_OK && end > p->size) p->size = end;
  if (rc == SQLITE_FULL) __atomic_fetch_add(&p->scratch->fullWrites, 1, __ATOMIC_RELAXED);
  return rc;
}

/* Shorter, the file takes less, and growing again is measured; longer, it is sparse, and the writes into it count
 * as growth. */
static int fileTruncate(sqlite3_file *f, sqlite3_int64 size) {
  ScratchFile *p = (ScratchFile *)f;
  int rc = p->real->pMethods->xTruncate(p->real, size);
  if (rc == SQLITE_OK && size < p->size) p->size = p->allowed = size;
  return rc;
}

static int fileSync(sqlite3_file *f, int flags) { return REAL(f)->pMethods->xSync(REAL(f), flags); }

static int fileSize(sqlite3_file *f, sqlite3_int64 *size) { return REAL(f)->pMethods->xFileSize(REAL(f), size); }

static int fileLock(sqlite3_file *f, int level) { return REAL(f)->pMethods->xLock(REAL(f), level); }

static int fileUnlock(sqlite3_file *f, int level) { return REAL(f)->pMethods->xUnlock(REAL(f), level); }

static int fileReserved(sqlite3_file *f, int *out) {
  return REAL(f)->pMethods->xCheckReservedLock(REAL(f), out);
}

static int fileControl(sqlite3_file *f, int op, void *argument) {
  ScratchFile *p = (ScratchFile *)f;
  if (op == SQLITE_FCNTL_CHUNK_SIZE) {
    p->chunked = *(int *)argument > 0;
  } else if (op == SQLITE_FCNTL_SIZE_HINT) { /* "unix" may take the space at once: the line first */
    sqlite3_int64 allowed = p->allowed;
    int rc = mayReach(p, *(sqlite3_int64 *)argument);
    if (rc != SQLITE_OK) return rc;
    rc = p->real->pMethods->xFileControl(p->real, op, argument);
    /* Only what "unix" reserved may be written without measuring; the rest is measured as the file grows. */
    if (rc != SQLITE_OK || !p->chunked) p->allowed = allowed;
    return rc;
  } else if (op == SQLITE_FCNTL_TEMPFILENAME) { /* a name for a temporary file: in the folder too */
    char *name = sqlite3_malloc(p->scratch->base->mxPathname + 2);
    int rc;
    if (name == 0) return SQLITE_NOMEM;
    rc = tempName(p->scratch, name);
    if (rc != SQLITE_OK) {
      sqlite3_free(name);
      return rc;
    }
    *(char **)argument = name;
    return SQLITE_OK;
  }
  return p->real->pMethods->xFileControl(p->real, op, argument);
}

static int fileSectorSize(sqlite3_file *f) { return REAL(f)->pMethods->xSectorSize(REAL(f)); }

static int fileCharacteristics(sqlite3_file *f) { return REAL(f)->pMethods->xDeviceCharacteristics(REAL(f)); }

static int fileShmMap(sqlite3_file *f, int region, int size, int extend, void volatile **out) {
  return REAL(f)->pMethods->xShmMap(REAL(f), region, size, extend, out);
}

static int fileShmLock(sqlite3_file *f, int offset, int n, int flags) {
  return REAL(f)->pMethods->xShmLock(REAL(f), offset, n, flags);
}

static void fileShmBarrier(sqlite3_file *f) { REAL(f)->pMethods->xShmBarrier(REAL(f)); }

static int fileShmUnmap(sqlite3_file *f, int remove) { return REAL(f)->pMethods->xShmUnmap(REAL(f), remove); }

static int fileFetch(sqlite3_file *f, sqlite3_int64 offset, int amount, void **out) {
  return REAL(f)->pMethods->xFetch(REAL(f), offset, amount, out);
}

static int fileUnfetch(sqlite3_file *f, sqlite3_int64 offset, void *page) {
  return REAL(f)->pMethods->xUnfetch(REAL(f), offset, page);
}

/* The methods of the VFS: xOpen of its own, every other one that of "unix". */

static int vfsOpen(sqlite3_vfs *v, sqlite3_filename name, sqlite3_file *f, int flags, int *outFlags) {
  Scratch *s = (Scratch *)v;
  ScratchFile *p = (ScratchFile *)f;
  const sqlite3_io_methods *real;
  sqlite3_int64 size = 0;
  int rc;
  /* Ours and the "unix" file blank: no methods until both are open, so a failed open is never closed. */
  memset(p, 0, (size_t)HEAD + (size_t)s->base->szOsFile);
  p->scratch = s;
  p->real = (sqlite3_file *)((char *)p + HEAD);
  if (name == 0) {
    /* The name must live as long as the file: "unix" keeps a pointer to it. */
    char *path = (char *)p->real + s->base->szOsFile;
    rc = tempName(s, path);
    if (rc != SQLITE_OK) return rc;
    name = path;
    flags |= SQLITE_OPEN_DELETEONCLOSE;
  }
  rc = s->base->xOpen(s->base, name, p->real, flags, outFlags);
  if (rc != SQLITE_OK) {
    if (p->real->pMethods) p->real->pMethods->xClose(p->real);
    return rc;
  }
  real = p->real->pMethods;
  p->methods.iVersion = real->iVersion < 3 ? real->iVersion : 3;
  p->methods.xClose = fileClose;
  p->methods.xRead = fileRead;
  p->methods.xWrite = fileWrite;
  p->methods.xTruncate = fileTruncate;
  p->methods.xSync = fileSync;
  p->methods.xFileSize = fileSize;
  p->methods.xLock = fileLock;
  p->methods.xUnlock = fileUnlock;
  p->methods.xCheckReservedLock = fileReserved;
  p->methods.xFileControl = fileControl;
  p->methods.xSectorSize = fileSectorSize;
  p->methods.xDeviceCharacteristics = fileCharacteristics;
  if (real->iVersion >= 2) { /* none where "unix" has none: SQLite asks for them before it uses WAL */
    p->methods.xShmMap = real->xShmMap ? fileShmMap : 0;
    p->methods.xShmLock = real->xShmLock ? fileShmLock : 0;
    p->methods.xShmBarrier = real->xShmBarrier ? fileShmBarrier : 0;
    p->methods.xShmUnmap = real->xShmUnmap ? fileShmUnmap : 0;
  }
  if (real->iVersion >= 3) {
    p->methods.xFetch = real->xFetch ? fileFetch : 0;
    p->methods.xUnfetch = real->xUnfetch ? fileUnfetch : 0;
  }
  if (real->xFileSize(p->real, &size) != SQLITE_OK) size = 0;
  p->size = p->allowed = size;
  p->file.pMethods = &p->methods;
  return SQLITE_OK;
}

static int vfsDelete(sqlite3_vfs *v, const char *name, int syncFolder) {
  return BASE(v)->xDelete(BASE(v), name, syncFolder);
}

static int vfsAccess(sqlite3_vfs *v, const char *name, int flags, int *out) {
  return BASE(v)->xAccess(BASE(v), name, flags, out);
}

static int vfsFullPathname(sqlite3_vfs *v, const char *name, int size, char *out) {
  return BASE(v)->xFullPathname(BASE(v), name, size, out);
}

static void *vfsDlOpen(sqlite3_vfs *v, const char *name) { return BASE(v)->xDlOpen(BASE(v), name); }

static void vfsDlError(sqlite3_vfs *v, int size, char *message) { BASE(v)->xDlError(BASE(v), size, message); }

static void (*vfsDlSym(sqlite3_vfs *v, void *library, const char *symbol))(void) {
  return BASE(v)->xDlSym(BASE(v), library, symbol);
}

static void vfsDlClose(sqlite3_vfs *v, void *library) { BASE(v)->xDlClose(BASE(v), library); }

static int vfsRandomness(sqlite3_vfs *v, int size, char *out) { return BASE(v)->xRandomness(BASE(v), size, out); }

static int vfsSleep(sqlite3_vfs *v, int microseconds) { return BASE(v)->xSleep(BASE(v), microseconds); }

static int vfsCurrentTime(sqlite3_vfs *v, double *now) { return BASE(v)->xCurrentTime(BASE(v), now); }

static int vfsLastError(sqlite3_vfs *v, int size, char *message) {
  return BASE(v)->xGetLastError(BASE(v), size, message);
}

static int vfsCurrentTimeInt64(sqlite3_vfs *v, sqlite3_int64 *now) {
  return BASE(v)->xCurrentTimeInt64(BASE(v), now);
}

static int vfsSetSystemCall(sqlite3_vfs *v, const char *name, sqlite3_syscall_ptr call) {
  return BASE(v)->xSetSystemCall(BASE(v), name, call);
}

static sqlite3_syscall_ptr vfsGetSystemCall(sqlite3_vfs *v, const char *name) {
  return BASE(v)->xGetSystemCall(BASE(v), name);
}

static const char *vfsNextSystemCall(sqlite3_vfs *v, const char *name) {
  return BASE(v)->xNextSystemCall(BASE(v), name);
}

/* The VFS of the folder and line, made and registered the first time; under `registry`. */
static int vfsFor(sqlite3_vfs *base, const char *folder, sqlite3_int64 keepBytes, double keepShare, Scratch **out) {
  Scratch *s;
  int rc;
  for (s = registered; s; s = s->next) {
    if (strcmp(s->folder, folder) == 0 && s->keepBytes == keepBytes && s->keepShare == keepShare) {
      *out = s;
      return SQLITE_OK;
    }
  }
  s = sqlite3_malloc(sizeof *s);
  if (s == 0) return SQLITE_NOMEM;
  memset(s, 0, sizeof *s);
  s->folder = sqlite3_mprintf("%s", folder);
  if (s->folder == 0) {
    sqlite3_free(s);
    return SQLITE_NOMEM;
  }
  do {
    sqlite3_snprintf(sizeof s->name, s->name, "aquarium-scratch-%d", ++made);
  } while (sqlite3_vfs_find(s->name) != 0);
  s->base = base;
  s->keepBytes = keepBytes;
  s->keepShare = keepShare;
  s->vfs.iVersion = base->iVersion < 3 ? base->iVersion : 3;
  s->vfs.szOsFile = HEAD + base->szOsFile + base->mxPathname + 2;
  s->vfs.mxPathname = base->mxPathname;
  s->vfs.zName = s->name;
  s->vfs.pAppData = s;
  s->vfs.xOpen = vfsOpen;
  s->vfs.xDelete = vfsDelete;
  s->vfs.xAccess = vfsAccess;
  s->vfs.xFullPathname = vfsFullPathname;
  s->vfs.xDlOpen = base->xDlOpen ? vfsDlOpen : 0;
  s->vfs.xDlError = base->xDlError ? vfsDlError : 0;
  s->vfs.xDlSym = base->xDlSym ? vfsDlSym : 0;
  s->vfs.xDlClose = base->xDlClose ? vfsDlClose : 0;
  s->vfs.xRandomness = vfsRandomness;
  s->vfs.xSleep = vfsSleep;
  s->vfs.xCurrentTime = vfsCurrentTime;
  s->vfs.xGetLastError = base->xGetLastError ? vfsLastError : 0;
  if (base->iVersion >= 2) s->vfs.xCurrentTimeInt64 = base->xCurrentTimeInt64 ? vfsCurrentTimeInt64 : 0;
  if (base->iVersion >= 3) {
    s->vfs.xSetSystemCall = base->xSetSystemCall ? vfsSetSystemCall : 0;
    s->vfs.xGetSystemCall = base->xGetSystemCall ? vfsGetSystemCall : 0;
    s->vfs.xNextSystemCall = base->xNextSystemCall ? vfsNextSystemCall : 0;
  }
  rc = sqlite3_vfs_register(&s->vfs, 0);
  if (rc != SQLITE_OK) {
    sqlite3_free(s->folder);
    sqlite3_free(s);
    return rc;
  }
  s->next = registered;
  registered = s;
  *out = s;
  return SQLITE_OK;
}

/* scratch_vfs(folder TEXT, keep_bytes INTEGER, keep_share REAL): the name of the VFS for the place. */
static void scratchVfs(sqlite3_context *context, int count, sqlite3_value **values) {
  const char *folder;
  int length, type, rc;
  sqlite3_int64 keepBytes;
  double keepShare;
  sqlite3_vfs *base;
  Scratch *s = 0;
  (void)count;
  if (sqlite3_value_type(values[0]) != SQLITE_TEXT) {
    sqlite3_result_error(context, "scratch_vfs: the folder is no text", -1);
    return;
  }
  folder = (const char *)sqlite3_value_text(values[0]);
  length = sqlite3_value_bytes(values[0]);
  if (folder == 0) {
    sqlite3_result_error_nomem(context);
    return;
  }
  if (folder[0] != '/' || (int)strlen(folder) != length) {
    sqlite3_result_error(context, "scratch_vfs: the folder is no absolute path", -1);
    return;
  }
  if (sqlite3_value_type(values[1]) != SQLITE_INTEGER || sqlite3_value_int64(values[1]) < 0) {
    sqlite3_result_error(context, "scratch_vfs: keep_bytes is no whole number of 0 or more", -1);
    return;
  }
  keepBytes = sqlite3_value_int64(values[1]);
  type = sqlite3_value_type(values[2]);
  keepShare = sqlite3_value_double(values[2]);
  if ((type != SQLITE_FLOAT && type != SQLITE_INTEGER) || !(keepShare >= 0.0 && keepShare <= 1.0)) {
    sqlite3_result_error(context, "scratch_vfs: keep_share is no number from 0 to 1", -1);
    return;
  }
  base = sqlite3_vfs_find("unix");
  if (base == 0) {
    sqlite3_result_error(context, "scratch_vfs: SQLite has no VFS unix", -1);
    return;
  }
  if (length + NAME_TAIL > base->mxPathname + 2) {
    sqlite3_result_error(context, "scratch_vfs: the folder is too long", -1);
    return;
  }
  pthread_mutex_lock(&registry);
  rc = vfsFor(base, folder, keepBytes, keepShare, &s);
  pthread_mutex_unlock(&registry);
  if (rc == SQLITE_NOMEM) {
    sqlite3_result_error_nomem(context);
  } else if (rc != SQLITE_OK) {
    sqlite3_result_error_code(context, rc);
  } else {
    sqlite3_result_text(context, s->name, -1, SQLITE_TRANSIENT);
  }
}

/* scratch_full_writes(name TEXT): the writes to files of that VFS that ended with SQLITE_FULL in this process. */
static void scratchFullWrites(sqlite3_context *context, int count, sqlite3_value **values) {
  const char *name = (const char *)sqlite3_value_text(values[0]);
  Scratch *s;
  (void)count;
  pthread_mutex_lock(&registry);
  for (s = registered; s; s = s->next) {
    if (name != 0 && strcmp(s->name, name) == 0) break;
  }
  pthread_mutex_unlock(&registry); /* a VFS is never freed: `s` stays valid */
  if (s == 0) {
    sqlite3_result_error(context, "scratch_full_writes: no VFS of scratch_vfs has this name", -1);
    return;
  }
  sqlite3_result_int64(context, __atomic_load_n(&s->fullWrites, __ATOMIC_RELAXED));
}

__attribute__((visibility("default"))) int sqlite3_scratchvfs_init(
    sqlite3 *db, char **message, const sqlite3_api_routines *api) {
  int rc;
  SQLITE_EXTENSION_INIT2(api);
  (void)message;
  rc = sqlite3_create_function(db, "scratch_vfs", 3, SQLITE_UTF8 | SQLITE_DIRECTONLY, 0, scratchVfs, 0, 0);
  if (rc == SQLITE_OK) {
    rc = sqlite3_create_function(db, "scratch_full_writes", 1, SQLITE_UTF8 | SQLITE_DIRECTONLY, 0, scratchFullWrites,
                                 0, 0);
  }
  return rc == SQLITE_OK ? SQLITE_OK_LOAD_PERMANENTLY : rc;
}
