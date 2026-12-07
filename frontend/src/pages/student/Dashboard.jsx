import { useEffect, useState, useCallback } from "react";
import { FiSearch, FiDownload } from "react-icons/fi";
import { schemesApi } from "@/api/schemes";
import { studentsApi } from "@/api/students";
import { searchApi } from "@/api/search";
import { getErrorMessage } from "@/api/axiosInstance";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { useDebounce } from "@/hooks/useDebounce";
import { Input } from "@/components/ui/Input";
import { Button } from "@/components/ui/Button";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/Tabs";
import { PageLoader, EmptyState, ErrorState } from "@/components/ui/Feedback";
import { FiltersPanel } from "@/components/FiltersPanel";
import { SchemeCard } from "@/components/SchemeCard";

const EMPTY_FILTERS = {};

export default function Dashboard() {
  const { user } = useAuth();
  const { toast } = useToast();
  const [query, setQuery] = useState("");
  const debouncedQuery = useDebounce(query, 400);
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [tab, setTab] = useState("recommended");
  const [downloadingReport, setDownloadingReport] = useState(false);

  const [recommended, setRecommended] = useState(null);
  const [searchResults, setSearchResults] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  async function handleDownloadReport(format) {
    setDownloadingReport(true);
    try {
      const response = await studentsApi.downloadReport(format);
      const blob = new Blob([response.data]);
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `eligible_schemes.${format}`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
      toast({ title: "Report downloaded", variant: "success" });
    } catch (err) {
      toast({ title: "Download failed", description: getErrorMessage(err), variant: "error" });
    } finally {
      setDownloadingReport(false);
    }
  }

  const loadRecommended = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const { data } = await schemesApi.checkEligibilityAll();
      setRecommended(data);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (user?.profile_completed) loadRecommended();
    else setLoading(false);
  }, [user, loadRecommended]);

  useEffect(() => {
    async function runSearch() {
      if (!debouncedQuery && Object.values(filters).every((v) => !v)) {
        setSearchResults(null);
        return;
      }
      setLoading(true);
      setError(null);
      try {
        if (debouncedQuery) {
          const { data } = await searchApi.semantic(debouncedQuery, 20);
          setSearchResults(data.results);
        } else {
          const cleanFilters = Object.fromEntries(Object.entries(filters).filter(([, v]) => v));
          const { data } = await schemesApi.search(cleanFilters);
          setSearchResults(data.results.map((scheme) => ({ scheme })));
        }
        setTab("search");
      } catch (err) {
        setError(getErrorMessage(err));
      } finally {
        setLoading(false);
      }
    }
    runSearch();
  }, [debouncedQuery, filters]);

  if (!user?.profile_completed) {
    return (
      <EmptyState
        title="Complete your profile to get started"
        description="We need a few details about you to match you with eligible government schemes."
      />
    );
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[260px_1fr]">
      <div className="hidden lg:block">
        <FiltersPanel filters={filters} onChange={setFilters} onReset={() => setFilters(EMPTY_FILTERS)} />
      </div>

      <div>
        <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-center">
          <div className="relative flex-1">
            <FiSearch className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" size={18} />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder='Try "scholarships for engineering students in Gujarat"'
              className="pl-10 h-12 text-base"
            />
          </div>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" loading={downloadingReport} onClick={() => handleDownloadReport("pdf")}>
              <FiDownload size={14} /> PDF
            </Button>
            <Button variant="outline" size="sm" loading={downloadingReport} onClick={() => handleDownloadReport("csv")}>
              <FiDownload size={14} /> CSV
            </Button>
            <Button variant="outline" size="sm" loading={downloadingReport} onClick={() => handleDownloadReport("xlsx")}>
              <FiDownload size={14} /> Excel
            </Button>
          </div>
        </div>

        <Tabs value={tab} onValueChange={setTab}>
          <TabsList className="mb-4">
            <TabsTrigger value="recommended">Recommended for You</TabsTrigger>
            {searchResults && <TabsTrigger value="search">Search Results</TabsTrigger>}
          </TabsList>

          <TabsContent value="recommended">
            {loading && <PageLoader label="Finding your best matches..." />}
            {!loading && error && <ErrorState message={error} onRetry={loadRecommended} />}
            {!loading && !error && recommended?.length === 0 && (
              <EmptyState title="No schemes found yet" description="Check back after the next scraper run, or try browsing all schemes." />
            )}
            {!loading && !error && recommended?.length > 0 && (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
                {recommended.map((r) => (
                  <SchemeCard key={r.scheme_id} scheme={r.scheme} eligibilityStatus={r.status} eligibilityScore={r.score} />
                ))}
              </div>
            )}
          </TabsContent>

          <TabsContent value="search">
            {loading && <PageLoader label="Searching..." />}
            {!loading && error && <ErrorState message={error} />}
            {!loading && !error && searchResults?.length === 0 && (
              <EmptyState title="No matching schemes" description="Try a different search term or adjust your filters." />
            )}
            {!loading && !error && searchResults?.length > 0 && (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
                {searchResults.map((r) => (
                  <SchemeCard key={r.scheme.id} scheme={r.scheme} semanticScore={r.semantic_score} />
                ))}
              </div>
            )}
          </TabsContent>
        </Tabs>
      </div>
    </div>
  );
}
