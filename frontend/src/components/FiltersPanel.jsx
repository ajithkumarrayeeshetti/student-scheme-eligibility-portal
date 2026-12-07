import { Label } from "@/components/ui/Label";
import { Input } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { Button } from "@/components/ui/Button";

const CATEGORIES = ["General", "OBC", "SC", "ST", "EWS"];
const GENDERS = ["male", "female", "other"];
const SCHEME_TYPES = ["Scholarship", "Fellowship", "Grant", "Loan Subsidy", "Stipend", "Other"];

export function FiltersPanel({ filters, onChange, onReset }) {
  function update(field, value) {
    onChange({ ...filters, [field]: value });
  }

  return (
    <div className="space-y-4 rounded-lg border border-border bg-card p-4">
      <div className="flex items-center justify-between">
        <h3 className="font-semibold">Filters</h3>
        <Button variant="ghost" size="sm" onClick={onReset}>Reset</Button>
      </div>

      <div>
        <Label htmlFor="f-state">State</Label>
        <Input id="f-state" value={filters.state || ""} onChange={(e) => update("state", e.target.value)} placeholder="e.g. Gujarat" />
      </div>

      <div>
        <Label htmlFor="f-course">Course</Label>
        <Input id="f-course" value={filters.course || ""} onChange={(e) => update("course", e.target.value)} placeholder="e.g. B.Tech" />
      </div>

      <div>
        <Label htmlFor="f-category">Category</Label>
        <Select id="f-category" value={filters.category || ""} onChange={(e) => update("category", e.target.value)}>
          <option value="">Any</option>
          {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
        </Select>
      </div>

      <div>
        <Label htmlFor="f-gender">Gender</Label>
        <Select id="f-gender" value={filters.gender || ""} onChange={(e) => update("gender", e.target.value)}>
          <option value="">Any</option>
          {GENDERS.map((g) => <option key={g} value={g}>{g[0].toUpperCase() + g.slice(1)}</option>)}
        </Select>
      </div>

      <div>
        <Label htmlFor="f-scheme-type">Scheme Type</Label>
        <Select id="f-scheme-type" value={filters.scheme_type || ""} onChange={(e) => update("scheme_type", e.target.value)}>
          <option value="">Any</option>
          {SCHEME_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
        </Select>
      </div>

      <div>
        <Label htmlFor="f-max-income">Max Income (₹)</Label>
        <Input id="f-max-income" type="number" min={0} value={filters.max_income || ""} onChange={(e) => update("max_income", e.target.value)} placeholder="e.g. 250000" />
      </div>

      <div>
        <Label htmlFor="f-min-benefit">Min Benefit Amount (₹)</Label>
        <Input id="f-min-benefit" type="number" min={0} value={filters.min_benefit_amount || ""} onChange={(e) => update("min_benefit_amount", e.target.value)} placeholder="e.g. 10000" />
      </div>

      <div>
        <Label htmlFor="f-deadline-before">Deadline Before</Label>
        <Input id="f-deadline-before" type="date" value={filters.deadline_before || ""} onChange={(e) => update("deadline_before", e.target.value)} />
      </div>
    </div>
  );
}
