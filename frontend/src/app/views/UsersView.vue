<script setup lang="ts">
// The accounts (SEC-09), for administrators: who signs in, with which role (UI-04), who has a second factor and when
// each last signed in. A new account gets its role at once, another account a new one later, never the signed-in user's
// own account; a new account and another account's password take the strength hint of the profile page; deleting asks
// with the dry run; for a lost device the second factor is switched off (block two-factor). Each of these commands asks
// for the signed-in user's password first (`reauthenticate`), the dialog does that.
import { Users } from "@lucide/vue";
import { useQuery, useQueryCache } from "@pinia/colada";
import { BAlert, BButton, BFormGroup, BFormInput, BFormSelect } from "bootstrap-vue-next";
import { computed, reactive, ref, useId } from "vue";
import {
  type AccountList,
  commands,
  delTwoFactor, // aquarium:block two-factor
  delUser,
  dirRole,
  dirUser,
  editPassword,
  editUser,
  exportUser,
  keys,
  newUser,
} from "../../api/generated";
import { ApiError } from "../../api/http";
import EmptyState from "../../components/EmptyState.vue";
import PasswordStrength from "../../components/PasswordStrength.vue";
import SkeletonLines from "../../components/SkeletonLines.vue";
import StatusBadge from "../../components/StatusBadge.vue";
import ExportButton from "../../transfer/ExportButton.vue";
import PageHeader from "../frame/PageHeader.vue";
import { problem, runConfirmed, useFeedback } from "../feedback";
import { readAgain } from "../polling";
import { sessionQuery, useTexts } from "../session";
import { vScrollable } from "../../components/scrolling";

type Account = AccountList["accounts"][number];
type Field = "name" | "password" | "repeat";

/** Accounts a page shows; "more" asks for that many more. */
const PAGE = 100;

const { t, format } = useTexts();
const id = useId();
const feedback = useFeedback();
const cache = useQueryCache();
const session = useQuery(sessionQuery);
const limit = ref(PAGE);
const list = useQuery({
  key: computed(() => keys.dirUser({ limit: limit.value })),
  query: ({ signal }) => dirUser({ limit: limit.value }, { signal }),
});
const accounts = computed(() => list.data.value?.accounts ?? []);
const roles = useQuery({ key: keys.dirRole({}), query: ({ signal }) => dirRole({}, { signal }) });
const roleOptions = computed(() =>
  (roles.data.value?.roles ?? []).map((role) => ({ value: role.name, text: role.name })),
);
/** The account whose role is being changed, and the role chosen for it. */
const changing = ref<Account | null>(null);
const newRole = ref("");

/** The form that is open: a new account, the password of one, or none. */
const editing = ref<"new" | Account | null>(null);
const form = reactive({ name: "", role: "operate", password: "", repeat: "" });
const wrong = reactive<Partial<Record<Field, string>>>({});
const busy = ref(false);
const words = computed(() => [
  editing.value === "new" ? form.name : (editing.value?.name ?? ""),
  session.data.value?.program.name ?? "",
]);

function open(what: "new" | Account): void {
  editing.value = what;
  changing.value = null;
  Object.assign(form, { name: "", role: "operate", password: "", repeat: "" });
  for (const name of ["name", "password", "repeat"] as const) {
    wrong[name] = undefined;
  }
}

function checked(): boolean {
  wrong.name = editing.value === "new" && form.name.trim() === "" ? t("vue.form.required") : undefined;
  wrong.password = form.password === "" ? t("vue.form.required") : undefined;
  wrong.repeat = form.repeat === "" ? t("vue.form.required") : undefined;
  if (wrong.repeat === undefined && form.password !== form.repeat) {
    wrong.repeat = t("web.password.mismatch");
  }
  return !(wrong.name ?? wrong.password ?? wrong.repeat);
}

async function refresh(): Promise<void> {
  await readAgain(cache, ["api", "dir_user"]);
  await readAgain(cache, ["api", "dir_role"]);
}

async function save(): Promise<void> {
  const target = editing.value;
  if (target === null || !checked()) {
    return;
  }
  const made = target === "new";
  const user = made ? form.name.trim() : target.name;
  busy.value = true;
  try {
    const report = await runConfirmed(
      made ? commands.newUser : commands.editPassword,
      {
        title: t(made ? "vue.users.new" : "vue.users.password"),
        question: t(made ? "vue.users.new_question" : "vue.users.password_question", { user }),
        action: t(made ? "vue.users.create" : "web.password.submit"),
      },
      () =>
        made
          ? newUser({ name: user, password: form.password, role: form.role })
          : editPassword({ user, password: form.password }),
    );
    if (report !== null) {
      editing.value = null;
      feedback.notify(t(made ? "accounts.created" : "accounts.password", { user }));
    }
  } catch (error) {
    const argument = error instanceof ApiError ? error.report?.argument : undefined;
    if (argument === "name" || argument === "password") {
      wrong[argument] = problem(error, t);
    } else {
      feedback.notify(problem(error, t), "danger");
    }
  } finally {
    busy.value = false;
    await refresh();
  }
}

async function act(call: () => Promise<string | null>): Promise<void> {
  busy.value = true;
  try {
    const message = await call();
    if (message !== null) {
      feedback.notify(message);
    }
  } catch (error) {
    feedback.notify(problem(error, t), "danger");
  } finally {
    busy.value = false;
    await refresh();
  }
}

const remove = (account: Account) =>
  act(async () => {
    const report = await runConfirmed(
      commands.delUser,
      {
        title: t("vue.users.delete_title"),
        question: t("vue.users.delete_question", { user: account.name }),
        action: t("vue.users.delete"),
        danger: true,
      },
      (flags) => delUser({ name: account.name, ...flags }),
      () => [t("accounts.would_deleted", { user: account.name })],
    );
    if (report === null) {
      return null;
    }
    const deleted = t("accounts.deleted", { user: account.name });
    // The cleanups run once the deletion committed; one that fails shows in the status.
    return report.cleanups_due.length === 0
      ? deleted
      : `${deleted} ${t("accounts.cleanups_due", { cleanups: report.cleanups_due.join(", ") })}`;
  });

function openRole(account: Account): void {
  editing.value = null;
  changing.value = account;
  newRole.value = account.role;
}

const changeRole = (account: Account) =>
  act(async () => {
    const role = newRole.value;
    if (role === account.role) {
      changing.value = null;
      return null;
    }
    const report = await runConfirmed(
      commands.editUser,
      {
        title: t("vue.users.role_title", { user: account.name }),
        question: t("vue.users.role_question", { user: account.name, role }),
        action: t("vue.users.role_change"),
      },
      () => editUser({ name: account.name, role }),
    );
    if (report === null) {
      return null;
    }
    changing.value = null;
    return t("accounts.role_changed", { user: account.name, role });
  });

// aquarium:begin block two-factor
const switchOff = (account: Account) =>
  act(async () => {
    const report = await runConfirmed(
      commands.delTwoFactor,
      {
        title: t("vue.users.two_factor_title"),
        question: t("vue.users.two_factor_question", { user: account.name }),
        action: t("vue.users.two_factor_off"),
        danger: true,
      },
      (flags) => delTwoFactor({ user: account.name, ...flags }),
    );
    return report === null ? null : t("accounts.two_factor_off", { user: account.name });
  });
// aquarium:end block two-factor
</script>

<template>
  <PageHeader :title="t('vue.users.title')">
    <template v-if="editing === null" #actions>
      <ExportButton :export="exportUser" />
      <BButton variant="primary" @click="open('new')">
        {{ t("vue.users.new") }}
      </BButton>
    </template>
  </PageHeader>
  <form
    v-if="editing !== null"
    class="card mb-3"
    novalidate
    @submit.prevent="save"
  >
    <div class="card-header">
      <h2 class="card-title">
        {{ editing === "new" ? t("vue.users.new") : t("vue.users.password_of", { user: editing.name }) }}
      </h2>
    </div>
    <div class="card-body vstack gap-3">
      <BFormGroup
        v-if="editing === 'new'"
        :label="t('vue.users.name')"
        :label-for="`${id}-name`"
        :invalid-feedback="wrong.name"
        :state="wrong.name ? false : null"
        class="mb-0"
      >
        <BFormInput
          :id="`${id}-name`"
          v-model="form.name"
          autocomplete="off"
          :state="wrong.name ? false : null"
        />
      </BFormGroup>
      <BFormGroup
        :label="t('web.password.new')"
        :label-for="`${id}-password`"
        :invalid-feedback="wrong.password"
        :state="wrong.password ? false : null"
        :description="t('vue.account.rules')"
        class="mb-0"
      >
        <BFormInput
          :id="`${id}-password`"
          v-model="form.password"
          type="password"
          autocomplete="new-password"
          :state="wrong.password ? false : null"
          :aria-describedby="`${id}-strength`"
        />
        <PasswordStrength :id="`${id}-strength`" :password="form.password" :words="words" />
      </BFormGroup>
      <BFormGroup
        :label="t('web.password.repeat')"
        :label-for="`${id}-repeat`"
        :invalid-feedback="wrong.repeat"
        :state="wrong.repeat ? false : null"
        class="mb-0"
      >
        <BFormInput
          :id="`${id}-repeat`"
          v-model="form.repeat"
          type="password"
          autocomplete="new-password"
          :state="wrong.repeat ? false : null"
        />
      </BFormGroup>
      <BFormGroup
        v-if="editing === 'new'"
        :label="t('vue.users.role')"
        :label-for="`${id}-role`"
        :description="t('vue.users.role_help')"
        class="mb-0"
      >
        <BFormSelect :id="`${id}-role`" v-model="form.role" :options="roleOptions" />
      </BFormGroup>
    </div>
    <div class="card-footer btn-list">
      <BButton type="submit" variant="primary" :disabled="busy">
        {{ editing === "new" ? t("vue.users.create") : t("web.password.submit") }}
      </BButton>
      <BButton variant="outline-secondary" :disabled="busy" @click="editing = null">
        {{ t("vue.users.cancel") }}
      </BButton>
    </div>
  </form>
  <form
    v-if="changing !== null"
    class="card mb-3"
    novalidate
    @submit.prevent="changeRole(changing)"
  >
    <div class="card-header">
      <h2 class="card-title">
        {{ t("vue.users.role_title", { user: changing.name }) }}
      </h2>
    </div>
    <div class="card-body">
      <BFormGroup
        :label="t('vue.users.role')"
        :label-for="`${id}-new-role`"
        :description="t('vue.users.role_help')"
        class="mb-0"
      >
        <BFormSelect :id="`${id}-new-role`" v-model="newRole" :options="roleOptions" />
      </BFormGroup>
    </div>
    <div class="card-footer btn-list">
      <BButton type="submit" variant="primary" :disabled="busy">
        {{ t("vue.users.role_change") }}
      </BButton>
      <BButton variant="outline-secondary" :disabled="busy" @click="changing = null">
        {{ t("vue.users.cancel") }}
      </BButton>
    </div>
  </form>
  <BAlert v-if="list.error.value !== null" :model-value="true" variant="danger">
    {{ t("vue.users.failed") }} {{ problem(list.error.value, t) }}
  </BAlert>
  <SkeletonLines v-if="list.isPending.value" :widths="[8, 6, 7]" />
  <div v-else class="card">
    <EmptyState v-if="accounts.length === 0" :icon="Users" :title="t('accounts.none')" />
    <div v-else v-scrollable class="table-responsive">
      <table class="table card-table table-vcenter">
        <thead>
          <tr>
            <th scope="col">
              {{ t("vue.users.name") }}
            </th>
            <th scope="col">
              {{ t("vue.users.role") }}
            </th>
            <th scope="col">
              {{ t("vue.users.last_login") }}
            </th>
            <th scope="col">
              <span class="visually-hidden">{{ t("vue.users.actions") }}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="account in accounts" :key="account.name">
            <td>
              {{ account.name }}
              <span v-if="account.name === session.data.value?.account.name" class="text-secondary">
                {{ t("vue.users.you") }}
              </span>
            </td>
            <td>
              <span class="d-flex flex-wrap gap-1">
                <StatusBadge :tone="account.role === 'admin' ? 'primary' : 'secondary'" :label="account.role" />
                <StatusBadge v-if="account.two_factor" tone="success" :label="t('accounts.two_factor')" />
              </span>
            </td>
            <td>
              {{ account.last_login ? format(new Date(account.last_login)) : t("accounts.never") }}
            </td>
            <td class="text-end">
              <div class="btn-list justify-content-end flex-nowrap">
                <BButton
                  v-if="account.name !== session.data.value?.account.name"
                  size="sm"
                  variant="outline-secondary"
                  :disabled="busy"
                  @click="openRole(account)"
                >
                  {{ t("vue.users.role_change") }}
                </BButton>
                <BButton
                  size="sm"
                  variant="outline-secondary"
                  :disabled="busy"
                  @click="open(account)"
                >
                  {{ t("vue.users.password") }}
                </BButton>
                <!-- aquarium:begin block two-factor -->
                <BButton
                  v-if="account.two_factor"
                  size="sm"
                  variant="outline-secondary"
                  :disabled="busy"
                  @click="switchOff(account)"
                >
                  {{ t("vue.users.two_factor_off") }}
                </BButton>
                <!-- aquarium:end block two-factor -->
                <BButton
                  size="sm"
                  variant="outline-danger"
                  :disabled="busy"
                  @click="remove(account)"
                >
                  {{ t("vue.users.delete") }}
                </BButton>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-if="list.data.value?.next" class="card-footer">
      <BButton variant="outline-secondary" @click="limit += PAGE">
        {{ t("vue.users.more") }}
      </BButton>
    </div>
  </div>
</template>
