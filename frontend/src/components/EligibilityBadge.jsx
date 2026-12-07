import { Badge } from "@/components/ui/Badge";

const STATUS_VARIANTS = {
  Eligible: "success",
  "Partially Eligible": "warning",
  "Not Eligible": "destructive",
};

export function EligibilityBadge({ status, score }) {
  if (!status) return null;
  return (
    <Badge variant={STATUS_VARIANTS[status] || "outline"}>
      {status}
      {typeof score === "number" && ` · ${Math.round(score)}%`}
    </Badge>
  );
}
