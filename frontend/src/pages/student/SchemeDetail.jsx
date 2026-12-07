import { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { FiExternalLink, FiBookmark, FiFileText, FiZap } from "react-icons/fi";
import { schemesApi } from "@/api/schemes";
import { chatbotApi } from "@/api/chatbot";
import { getErrorMessage } from "@/api/axiosInstance";
import { useAuth } from "@/context/AuthContext";
import { useSavedSchemes } from "@/hooks/useSavedSchemes";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { EligibilityBadge } from "@/components/EligibilityBadge";
import { DeadlineCountdown } from "@/components/DeadlineCountdown";
import { PageLoader, ErrorState } from "@/components/ui/Feedback";
import { formatCurrency, cn } from "@/lib/utils";

export default function SchemeDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const { isSaved, toggleSaved } = useSavedSchemes();

  const [scheme, setScheme] = useState(null);
  const [eligibility, setEligibility] = useState(null);
  const [aiSummary, setAiSummary] = useState(null);
  const [aiLoading, setAiLoading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const { data } = await schemesApi.getById(id);
        setScheme(data);

        if (user?.profile_completed) {
          try {
            const { data: eligData } = await schemesApi.checkEligibility(id);
            setEligibility(eligData);
          } catch {
            /* eligibility check is best-effort on this page */
          }
        }
      } catch (err) {
        setError(getErrorMessage(err));
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [id, user]);

  async function generateAiSummary() {
    setAiLoading(true);
    try {
      const { data } = await chatbotApi.ask({ message: "Explain this scheme to me", scheme_id: id, top_k: 1 });
      setAiSummary(data);
    } catch {
      setAiSummary({ answer: "Could not generate an AI summary right now. Please try again later.", grounded: false });
    } finally {
      setAiLoading(false);
    }
  }

  if (loading) return <PageLoader label="Loading scheme details..." />;
  if (error) return <ErrorState message={error} />;
  if (!scheme) return null;

  const rules = scheme.eligibility_rules || {};
  const saved = isSaved(scheme.id);

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <Badge variant="secondary">{scheme.scheme_type}</Badge>
          {eligibility && <EligibilityBadge status={eligibility.status} score={eligibility.score} />}
        </div>
        <div className="flex items-start justify-between gap-4">
          <h1 className="text-2xl font-bold sm:text-3xl">{scheme.title}</h1>
          <button
            onClick={() => toggleSaved(scheme.id)}
            className={cn("shrink-0 rounded-md border border-input p-2.5 text-muted-foreground hover:bg-accent", saved && "border-primary text-primary")}
            aria-label={saved ? "Unsave" : "Save"}
          >
            <FiBookmark size={20} fill={saved ? "currentColor" : "none"} />
          </button>
        </div>
      </div>

      <DeadlineCountdown deadline={scheme.deadline} />

      <div className="grid grid-cols-1 gap-6 md:grid-cols-3">
        <div className="space-y-6 md:col-span-2">
          <Card>
            <CardHeader><CardTitle>Description</CardTitle></CardHeader>
            <CardContent><p className="text-sm leading-relaxed text-muted-foreground">{scheme.description}</p></CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle>Benefits</CardTitle></CardHeader>
            <CardContent>
              <p className="mb-1 text-lg font-semibold text-foreground">{formatCurrency(scheme.benefit_amount)}</p>
              <p className="text-sm text-muted-foreground">{scheme.benefits}</p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle>Eligibility Criteria</CardTitle></CardHeader>
            <CardContent>
              <ul className="space-y-1.5 text-sm text-muted-foreground">
                {(rules.min_age || rules.max_age) && <li>Age: {rules.min_age ?? 0}–{rules.max_age ?? "no upper limit"} years</li>}
                {rules.categories?.length > 0 && <li>Categories: {rules.categories.join(", ")}</li>}
                {rules.max_income != null && <li>Maximum family income: {formatCurrency(rules.max_income)}</li>}
                {rules.states?.length > 0 && <li>States: {rules.states.join(", ")}</li>}
                {rules.genders?.length > 0 && <li>Gender: {rules.genders.join(", ")}</li>}
                {rules.education_levels?.length > 0 && <li>Education levels: {rules.education_levels.join(", ")}</li>}
                {rules.courses?.length > 0 && <li>Courses: {rules.courses.join(", ")}</li>}
                {rules.min_cgpa != null && <li>Minimum CGPA: {rules.min_cgpa}</li>}
                {rules.disability_required && <li>Requires disability status</li>}
                {rules.minority_required && <li>Requires minority status</li>}
                {!Object.values(rules).some((v) => (Array.isArray(v) ? v.length : v)) && <li>No specific restrictions listed.</li>}
              </ul>

              {eligibility && (
                <div className="mt-4 rounded-md bg-muted/50 p-3">
                  <p className="mb-2 text-sm font-semibold">Your Eligibility: <EligibilityBadge status={eligibility.status} score={eligibility.score} /></p>
                  <ul className="space-y-1 text-xs text-muted-foreground">
                    {eligibility.reasons.map((r) => (
                      <li key={r.criterion} className={r.passed ? "" : "text-destructive"}>
                        {r.passed ? "✓" : "✗"} {r.detail}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle className="flex items-center gap-2"><FiFileText size={18} /> Documents Required</CardTitle></CardHeader>
            <CardContent>
              {scheme.documents_required?.length > 0 ? (
                <ul className="list-inside list-disc space-y-1 text-sm text-muted-foreground">
                  {scheme.documents_required.map((doc) => <li key={doc}>{doc}</li>)}
                </ul>
              ) : (
                <p className="text-sm text-muted-foreground">Not specified in our records — check the official link below.</p>
              )}
            </CardContent>
          </Card>
        </div>

        <div className="space-y-6">
          <Card>
            <CardContent className="p-5">
              <a
                href={scheme.application_link || scheme.source_url || "#"}
                target="_blank"
                rel="noopener noreferrer"
                className="flex w-full items-center justify-center gap-2 rounded-md bg-primary py-2.5 text-sm font-medium text-primary-foreground hover:bg-primary/90"
              >
                Apply / Official Link <FiExternalLink size={14} />
              </a>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base"><FiZap size={16} className="text-primary" /> AI Summary</CardTitle>
            </CardHeader>
            <CardContent>
              {!aiSummary && (
                <Button onClick={generateAiSummary} loading={aiLoading} variant="outline" className="w-full">
                  Generate AI Summary
                </Button>
              )}
              {aiSummary && <p className="text-sm text-muted-foreground">{aiSummary.answer}</p>}
            </CardContent>
          </Card>
        </div>
      </div>

      <Link to="/dashboard" className="inline-block text-sm text-primary hover:underline">← Back to Dashboard</Link>
    </div>
  );
}
