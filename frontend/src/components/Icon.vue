<script setup lang="ts">
import sprite from '../assets/icons.svg'
withDefaults(defineProps<{ name: string; size?: number }>(), { size: 18 })
</script>
<template>
  <svg aria-hidden="true" :width="size" :height="size">
    <use :href="sprite + '#' + name" />
  </svg>
</template>
