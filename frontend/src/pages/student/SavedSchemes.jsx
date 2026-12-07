import { useEffect, useState } from "react";
import { schemesApi } from "@/api/schemes";
import { useSavedSchemes } from "@/hooks/useSavedSchemes";
import { SchemeCard } from "@/components/SchemeCard";
import { PageLoader, EmptyState } from "@/components/ui/Feedback";

export default function SavedSchemes() {
  const { savedIds } = useSavedSchemes();
  const [schemes, setSchemes] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      setLoading(true);
      try {
        const results = await Promise.all(
          savedIds.map((id) => schemesApi.getById(id).then((r) => r.data).catch(() => null))
        );
        setSchemes(results.filter(Boolean));
      } finally {
        setLoading(false);
      }
    }
    if (savedIds.length > 0) load();
    else {
      setSchemes([]);
      setLoading(false);
    }
  }, [savedIds]);

  if (loading) return <PageLoader label="Loading saved schemes..." />;

  if (schemes.length === 0) {
    return (
      <EmptyState
        title="No saved schemes yet"
        description='Tap the bookmark icon on any scheme card to save it here for quick access.'
      />
    );
  }

  return (
    <div>
      <h1 className="mb-6 text-2xl font-bold">Saved Schemes</h1>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {schemes.map((scheme) => (
          <SchemeCard key={scheme.id} scheme={scheme} />
        ))}
      </div>
    </div>
  );
}
