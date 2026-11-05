<script setup lang="ts">
// A form with useForm and a Zod schema (UI-08): the browser checks what the server checks, each error goes to its
// field, and what belongs to no field shows above the button. Here the "server" refuses every second send.
import { BButton, BFormGroup, BFormInput } from "bootstrap-vue-next";
import { useId } from "vue";
import { z } from "zod";
import { useFeedback } from "../../app/feedback";
import { useForm } from "../../app/form";
import { useTexts } from "../../app/session";
import FormProblems from "../../components/FormProblems.vue";

const { t } = useTexts();
const id = useId();
const feedback = useFeedback();
const schema = z.object({ name: z.string().min(2), copies: z.number().int().min(1).max(9) });
let sent = 0;
const form = useForm(schema, { name: "", copies: 1 }, async () => {
  sent += 1;
  if (sent % 2 === 0) {
    throw new Error(t("vue.workbench.sample.refused"));
  }
  feedback.notify(t("vue.workbench.sample.saved"));
});
</script>

<template>
  <form class="vstack gap-3" novalidate @submit.prevent="form.send">
    <BFormGroup
      :label="t('vue.workbench.sample.name')"
      :label-for="`${id}-name`"
      :invalid-feedback="form.errors.name"
      :state="form.state('name')"
      class="mb-0"
    >
      <BFormInput :id="`${id}-name`" v-model="form.values.name" :state="form.state('name')" />
    </BFormGroup>
    <BFormGroup
      :label="t('vue.workbench.sample.copies')"
      :label-for="`${id}-copies`"
      :invalid-feedback="form.errors.copies"
      :state="form.state('copies')"
      class="mb-0"
    >
      <BFormInput
        :id="`${id}-copies`"
        v-model.number="form.values.copies"
        type="number"
        :state="form.state('copies')"
      />
    </BFormGroup>
    <FormProblems :failure="form.failure" :changed="form.changed" />
    <div>
      <BButton type="submit" variant="primary" :disabled="form.busy">
        {{ t("vue.workbench.sample.button") }}
      </BButton>
    </div>
  </form>
</template>
