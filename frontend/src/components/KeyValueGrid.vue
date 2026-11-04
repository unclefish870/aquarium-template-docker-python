<script setup lang="ts">
// Facts as name and value (STK-02): Tabler's datagrid as a description list, for the page "About", the details of a
// job and the system profile. The names stand above their values in as many columns as fit, or, horizontal, beside
// them one fact per line. A value can be more than text through the slot `value`.
export interface KeyValue {
  key: string;
  label: string;
  value?: string | number;
}

defineProps<{ items: readonly KeyValue[]; horizontal?: boolean }>();
</script>

<template>
  <dl class="datagrid" :class="{ 'datagrid-horizontal': horizontal }">
    <div v-for="item in items" :key="item.key" class="datagrid-item">
      <dt class="datagrid-title">
        {{ item.label }}
      </dt>
      <dd class="datagrid-content">
        <slot name="value" :item="item">
          {{ item.value }}
        </slot>
      </dd>
    </div>
  </dl>
</template>
