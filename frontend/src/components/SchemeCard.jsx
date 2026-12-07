import { Link } from "react-router-dom";
import { FiBookmark, FiCalendar, FiExternalLink } from "react-icons/fi";
import { Card, CardContent } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { EligibilityBadge } from "@/components/EligibilityBadge";
import { formatCurrency, formatDate, daysUntil, cn } from "@/lib/utils";
import { useSavedSchemes } from "@/hooks/useSavedSchemes";

export function SchemeCard({ scheme, eligibilityStatus, eligibilityScore, semanticScore }) {
  const { isSaved, toggleSaved } = useSavedSchemes();
  const saved = isSaved(scheme.id);
  const remaining = daysUntil(scheme.deadline);

  return (
    <Card className="flex flex-col transition-shadow hover:shadow-md">
      <CardContent className="flex flex-1 flex-col p-5">
        <div className="mb-2 flex items-start justify-between gap-2">
          <Badge variant="secondary">{scheme.scheme_type}</Badge>
          <button
            onClick={() => toggleSaved(scheme.id)}
            className={cn("shrink-0 text-muted-foreground hover:text-primary", saved && "text-primary")}
            aria-label={saved ? "Unsave scheme" : "Save scheme"}
          >
            <FiBookmark size={18} fill={saved ? "currentColor" : "none"} />
          </button>
        </div>

        <Link to={`/schemes/${scheme.id}`} className="mb-1">
          <h3 className="line-clamp-2 font-semibold leading-snug hover:text-primary">{scheme.title}</h3>
        </Link>
        <p className="line-clamp-2 mb-3 text-sm text-muted-foreground">{scheme.description}</p>

        <div className="mb-3 flex flex-wrap gap-2">
          {eligibilityStatus && <EligibilityBadge status={eligibilityStatus} score={eligibilityScore} />}
          {typeof semanticScore === "number" && (
            <Badge variant="outline">Relevance {Math.round(semanticScore * 100)}%</Badge>
          )}
        </div>

        <div className="mt-auto flex items-center justify-between border-t border-border pt-3 text-sm">
          <span className="font-medium text-foreground">{formatCurrency(scheme.benefit_amount)}</span>
          {scheme.deadline && (
            <span className={cn("flex items-center gap-1 text-xs", remaining !== null && remaining <= 14 ? "text-destructive" : "text-muted-foreground")}>
              <FiCalendar size={12} />
              {remaining !== null && remaining >= 0 ? `${remaining}d left` : formatDate(scheme.deadline)}
            </span>
          )}
        </div>

        <Link
          to={`/schemes/${scheme.id}`}
          className="mt-3 flex items-center justify-center gap-1.5 rounded-md border border-input py-2 text-sm font-medium hover:bg-accent"
        >
          View Details
          <FiExternalLink size={14} />
        </Link>
      </CardContent>
    </Card>
  );
}
