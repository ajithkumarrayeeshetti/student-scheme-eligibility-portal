import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";

/**
 * Standard shadcn/ui `cn()` utility: combines conditional classnames (clsx)
 * then resolves Tailwind class conflicts (tailwind-merge), e.g.
 * cn("px-2", condition && "px-4") -> "px-4" wins, not both applied.
 */
export function cn(...inputs) {
  return twMerge(clsx(inputs));
}

export function formatCurrency(amount) {
  if (amount === null || amount === undefined) return "Not specified";
  return `₹${Number(amount).toLocaleString("en-IN")}`;
}

export function formatDate(dateString) {
  if (!dateString) return "Not specified";
  const date = new Date(dateString);
  return date.toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" });
}

export function daysUntil(dateString) {
  if (!dateString) return null;
  const now = new Date();
  const deadline = new Date(dateString);
  const diffMs = deadline.getTime() - now.getTime();
  return Math.ceil(diffMs / (1000 * 60 * 60 * 24));
}
