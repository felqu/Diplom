<script setup lang="ts">
import Icon from './Icon.vue'
</script>
<template>
  <span class="brand"><Icon name="ChartNoAxesCombined" :size="28" />мера</span>
</template>
<style scoped>
.brand {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-weight: 600;
  font-size: 26px;
  letter-spacing: -0.025em;
}
</style>
