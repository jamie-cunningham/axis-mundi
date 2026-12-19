// Placeholder portraits: a stable color and initial per name.
export function hue(name: string): number {
	let h = 0;
	for (const c of name) h = (h * 31 + c.charCodeAt(0)) % 360;
	return h;
}

export function initial(name: string): string {
	return (name.trim()[0] ?? '?').toUpperCase();
}
