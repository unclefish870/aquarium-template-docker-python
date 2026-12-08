<script setup lang="ts">
// The roles (UI-04), for administrators: the fixed roles read, operate and admin, which follow the commands' levels,
// and the custom roles, each with what it grants. A custom role is made empty or like another role, gets its commands
// in a table with a box per command, is renamed or deleted once no account has it; the management of accounts and roles
// is never among its commands. Each change asks for the signed-in user's password first (`reauthenticate`), the dialog
// does that. A custom role with commands of the level `admin` may be an access's role: its table then says what stays
// closed from outside all the same (block external-access).
import { KeyRound } from "@lucide/vue";
import { useQuery, useQueryCache } from "@pinia/colada";
import { BAlert, BButton, BFormCheckbox, BFormGroup, BFormInput, BFormSelect } from "bootstrap-vue-next";
import { computed, reactive, ref, useId } from "vue";
import {
  type CommandInfo,
  commands,
  delRole,
  dirRole,
  editRole,
  exportRole,
  keys,
  newRole,
  type RoleList,
  renRole,
  typeRole,
} from "../../api/generated";
import { ApiError } from "../../api/http";
import EmptyState from "../../components/EmptyState.vue";
import SkeletonLines from "../../components/SkeletonLines.vue";
import StatusBadge from "../../components/StatusBadge.vue";
import { vScrollable } from "../../components/scrolling";
import OutsideNotice from "../../outside/OutsideNotice.vue"; // aquarium:block external-access
import ExportButton from "../../transfer/ExportButton.vue";
import PageHeader from "../frame/PageHeader.vue";
import { problem, runConfirmed, useFeedback } from "../feedback";
import { commandText } from "../palette";
import { readAgain } from "../polling";
import { keyOf } from "../rights";
import { useTexts } from "../session";

type Role = RoleList["roles"][number];

const { t } = useTexts();
const id = useId();
const feedback = useFeedback();
const cache = useQueryCache();
const list = useQuery({ key: keys.dirRole({}), query: ({ signal }) => dirRole({}, { signal }) });
const roles = computed(() => list.data.value?.roles ?? []);

/** Every command a custom role can grant, by its name as the CLI writes it. */
const grantable: readonly CommandInfo[] = Object.values(commands)
  .filter((info) => info.grant === "role")
  .sort((a, b) => a.command.localeCompare(b.command));

/** What is open: a new role, the commands of one, its new name, or nothing. */
const editing = ref<{ kind: "new" } | { kind: "rights" | "rename"; role: Role } | null>(null);
const form = reactive({ name: "", like: "", rename: "" });
const chosen = ref<Set<string>>(new Set());
const granted = ref<readonly string[]>([]);
const wrong = ref<string | undefined>(undefined);
const busy = ref(false);
const likeOptions = computed(() => [
  { value: "", text: t("vue.roles.like_none") },
  ...roles.value.map((role) => ({ value: role.name, text: role.name })),
]);

async function refresh(): Promise<void> {
  await readAgain(cache, ["api", "dir_role"]);
}

async function act(call: () => Promise<string | null>): Promise<void> {
  busy.value = true;
  wrong.value = undefined;
  try {
    const message = await call();
    if (message !== null) {
      feedback.notify(message);
      editing.value = null;
    }
  } catch (error) {
    const argument = error instanceof ApiError ? error.report?.argument : undefined;
    if (argument === "name" || argument === "new-name") {
      wrong.value = problem(error, t);
    } else {
      feedback.notify(problem(error, t), "danger");
    }
  } finally {
    busy.value = false;
    await refresh();
  }
}

function openNew(): void {
  Object.assign(form, { name: "", like: "", rename: "" });
  wrong.value = undefined;
  editing.value = { kind: "new" };
}

async function openRights(role: Role): Promise<void> {
  wrong.value = undefined;
  try {
    const shown = await typeRole({ name: role.name });
    granted.value = shown.commands;
    chosen.value = new Set(shown.commands);
    editing.value = { kind: "rights", role };
  } catch (error) {
    feedback.notify(problem(error, t), "danger");
  }
}

function openRename(role: Role): void {
  form.rename = role.name;
  wrong.value = undefined;
  editing.value = { kind: "rename", role };
}

function toggle(key: string, on: boolean): void {
  const next = new Set(chosen.value);
  if (on) {
    next.add(key);
  } else {
    next.delete(key);
  }
  chosen.value = next;
}

/** Whether the role of the open table grants the command; a fixed role by its level, which the table only shows. */
function grants(info: CommandInfo): boolean {
  const open = editing.value;
  if (open?.kind === "rights" && open.role.fixed) {
    return open.role.name === "admin" || granted.value.includes(keyOf(info));
  }
  return chosen.value.has(keyOf(info));
}

// aquarium:begin block external-access
/** Whether the custom role being edited would grant a command of the level `admin`. */
const adminLevel = computed(
  () =>
    editing.value?.kind === "rights" &&
    !editing.value.role.fixed &&
    grantable.some((info) => info.level === "admin" && chosen.value.has(keyOf(info))),
);
// aquarium:end block external-access

const create = () =>
  act(async () => {
    const name = form.name.trim();
    if (name === "") {
      wrong.value = t("vue.form.required");
      return null;
    }
    const report = await runConfirmed(
      commands.newRole,
      {
        title: t("vue.roles.new"),
        question: t("vue.roles.new_question", { role: name }),
        action: t("vue.roles.create"),
      },
      () => newRole({ name, ...(form.like === "" ? {} : { like: form.like }) }),
    );
    return report === null ? null : t("roles.created", { role: name });
  });

const saveRights = (role: Role) =>
  act(async () => {
    const allow = [...chosen.value].filter((key) => !granted.value.includes(key));
    const deny = granted.value.filter((key) => !chosen.value.has(key));
    if (allow.length === 0 && deny.length === 0) {
      editing.value = null;
      return null;
    }
    const report = await runConfirmed(
      commands.editRole,
      {
        title: t("vue.roles.rights_title", { role: role.name }),
        question: t("vue.roles.rights_question", {
          role: role.name,
          allowed: String(allow.length),
          denied: String(deny.length),
        }),
        action: t("vue.roles.save"),
      },
      () =>
        editRole({
          name: role.name,
          ...(allow.length > 0 ? { allow: allow.join(",") } : {}),
          ...(deny.length > 0 ? { deny: deny.join(",") } : {}),
        }),
    );
    return report === null ? null : t("roles.changed", { role: role.name });
  });

const rename = (role: Role) =>
  act(async () => {
    const name = form.rename.trim();
    const report = await runConfirmed(
      commands.renRole,
      {
        title: t("vue.roles.rename_title"),
        question: t("vue.roles.rename_question", { role: role.name, name }),
        action: t("vue.roles.rename"),
      },
      () => renRole({ name: role.name, new_name: name }),
    );
    return report === null ? null : t("roles.renamed", { role: name });
  });

const remove = (role: Role) =>
  act(async () => {
    const report = await runConfirmed(
      commands.delRole,
      {
        title: t("vue.roles.delete_title"),
        question: t("vue.roles.delete_question", { role: role.name }),
        action: t("vue.roles.delete"),
        danger: true,
      },
      (flags) => delRole({ name: role.name, ...flags }),
      () => [t("roles.would_deleted", { role: role.name })],
    );
    return report === null ? null : t("roles.deleted", { role: role.name });
  });
</script>

<template>
  <PageHeader :title="t('vue.roles.title')">
    <template v-if="editing === null" #actions>
      <ExportButton :export="exportRole" />
      <BButton variant="primary" @click="openNew">
        {{ t("vue.roles.new") }}
      </BButton>
    </template>
  </PageHeader>
  <p class="text-secondary">
    {{ t("vue.roles.about") }}
  </p>
  <form
    v-if="editing?.kind === 'new'"
    class="card mb-3"
    novalidate
    @submit.prevent="create"
  >
    <div class="card-header">
      <h2 class="card-title">
        {{ t("vue.roles.new") }}
      </h2>
    </div>
    <div class="card-body vstack gap-3">
      <BFormGroup
        :label="t('vue.roles.name')"
        :label-for="`${id}-name`"
        :description="t('vue.roles.name_rule')"
        :invalid-feedback="wrong"
        :state="wrong ? false : null"
        class="mb-0"
      >
        <BFormInput
          :id="`${id}-name`"
          v-model="form.name"
          autocomplete="off"
          :state="wrong ? false : null"
        />
      </BFormGroup>
      <BFormGroup :label="t('vue.roles.like')" :label-for="`${id}-like`" class="mb-0">
        <BFormSelect :id="`${id}-like`" v-model="form.like" :options="likeOptions" />
      </BFormGroup>
    </div>
    <div class="card-footer btn-list">
      <BButton type="submit" variant="primary" :disabled="busy">
        {{ t("vue.roles.create") }}
      </BButton>
      <BButton variant="outline-secondary" :disabled="busy" @click="editing = null">
        {{ t("vue.users.cancel") }}
      </BButton>
    </div>
  </form>
  <form
    v-if="editing?.kind === 'rename'"
    class="card mb-3"
    novalidate
    @submit.prevent="rename(editing.role)"
  >
    <div class="card-header">
      <h2 class="card-title">
        {{ t("vue.roles.rename_title") }}
      </h2>
    </div>
    <div class="card-body">
      <BFormGroup
        :label="t('vue.roles.new_name')"
        :label-for="`${id}-rename`"
        :description="t('vue.roles.name_rule')"
        :invalid-feedback="wrong"
        :state="wrong ? false : null"
        class="mb-0"
      >
        <BFormInput
          :id="`${id}-rename`"
          v-model="form.rename"
          autocomplete="off"
          :state="wrong ? false : null"
        />
      </BFormGroup>
    </div>
    <div class="card-footer btn-list">
      <BButton type="submit" variant="primary" :disabled="busy">
        {{ t("vue.roles.rename") }}
      </BButton>
      <BButton variant="outline-secondary" :disabled="busy" @click="editing = null">
        {{ t("vue.users.cancel") }}
      </BButton>
    </div>
  </form>
  <form
    v-if="editing?.kind === 'rights'"
    class="card mb-3"
    novalidate
    @submit.prevent="saveRights(editing.role)"
  >
    <div class="card-header">
      <h2 class="card-title">
        {{ t("vue.roles.rights_title", { role: editing.role.name }) }}
      </h2>
    </div>
    <div class="card-body">
      <p class="text-secondary">
        {{ editing.role.fixed ? t("vue.roles.fixed_rights") : t("vue.roles.own_rights") }}
      </p>
      <!-- aquarium:begin block external-access -->
      <OutsideNotice v-if="adminLevel" strong class="mb-3" />
      <!-- aquarium:end block external-access -->
      <div v-scrollable class="table-responsive">
        <table class="table table-sm table-vcenter mb-0">
          <caption class="visually-hidden">
            {{ t("vue.roles.rights_title", { role: editing.role.name }) }}
          </caption>
          <thead>
            <tr>
              <th scope="col">
                {{ t("vue.roles.command") }}
              </th>
              <th scope="col">
                {{ t("vue.roles.level") }}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="info in grantable" :key="info.command">
              <td>
                <BFormCheckbox
                  :model-value="grants(info)"
                  :disabled="editing.role.fixed || busy"
                  @update:model-value="(on) => toggle(keyOf(info), on === true)"
                >
                  <code>{{ info.command }}</code>
                  <span class="text-secondary ms-2">{{ t(commandText(info)) }}</span>
                </BFormCheckbox>
              </td>
              <td>
                <StatusBadge :tone="info.level === 'admin' ? 'warning' : 'secondary'" :label="info.level" />
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
    <div class="card-footer btn-list">
      <BButton
        v-if="!editing.role.fixed"
        type="submit"
        variant="primary"
        :disabled="busy"
      >
        {{ t("vue.roles.save") }}
      </BButton>
      <BButton variant="outline-secondary" :disabled="busy" @click="editing = null">
        {{ editing.role.fixed ? t("vue.roles.close") : t("vue.users.cancel") }}
      </BButton>
    </div>
  </form>
  <BAlert v-if="list.error.value !== null" :model-value="true" variant="danger">
    {{ t("vue.roles.failed") }} {{ problem(list.error.value, t) }}
  </BAlert>
  <SkeletonLines v-if="list.isPending.value" :widths="[6, 7, 5]" />
  <div v-else class="card">
    <EmptyState v-if="roles.length === 0" :icon="KeyRound" :title="t('roles.none')" />
    <div v-else v-scrollable class="table-responsive">
      <table class="table card-table table-vcenter">
        <thead>
          <tr>
            <th scope="col">
              {{ t("vue.roles.name") }}
            </th>
            <th scope="col">
              {{ t("vue.roles.grants") }}
            </th>
            <th scope="col">
              {{ t("vue.roles.accounts") }}
            </th>
            <th scope="col">
              <span class="visually-hidden">{{ t("vue.users.actions") }}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="role in roles" :key="role.name">
            <td>
              {{ role.name }}
              <StatusBadge
                v-if="role.fixed"
                tone="secondary"
                :label="t('roles.fixed')"
                class="ms-1"
              />
            </td>
            <td>
              {{
                role.fixed
                  ? t(`vue.roles.fixed_${role.name}`)
                  : t("roles.commands", { count: role.commands.length })
              }}
            </td>
            <td>{{ role.accounts }}</td>
            <td class="text-end">
              <div class="btn-list justify-content-end flex-nowrap">
                <BButton
                  size="sm"
                  variant="outline-secondary"
                  :disabled="busy"
                  @click="openRights(role)"
                >
                  {{ role.fixed ? t("vue.roles.show") : t("vue.roles.rights") }}
                </BButton>
                <template v-if="!role.fixed">
                  <BButton
                    size="sm"
                    variant="outline-secondary"
                    :disabled="busy"
                    @click="openRename(role)"
                  >
                    {{ t("vue.roles.rename") }}
                  </BButton>
                  <BButton
                    size="sm"
                    variant="outline-danger"
                    :disabled="busy || role.accounts > 0"
                    :title="role.accounts > 0 ? t('vue.roles.in_use') : undefined"
                    @click="remove(role)"
                  >
                    {{ t("vue.roles.delete") }}
                  </BButton>
                </template>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
