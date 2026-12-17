export const price = (level: number | null) => (level ? "$".repeat(level) : "");

export const cuisineLabel = (key: string) =>
  key.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

export const count = (n: number) => n.toLocaleString();
