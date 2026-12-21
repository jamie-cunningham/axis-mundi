<svelte:options namespace="svg" />

<script lang="ts">
	let { layer }: { layer: { y: number } } = $props();
</script>

<rect class="stripe" y={layer.y} width="60" height="2" />
