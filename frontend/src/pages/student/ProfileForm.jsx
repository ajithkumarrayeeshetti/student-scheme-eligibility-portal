import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { studentsApi } from "@/api/students";
import { getErrorMessage } from "@/api/axiosInstance";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Label } from "@/components/ui/Label";
import { Select } from "@/components/ui/Select";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/Card";

const GENDERS = ["male", "female", "other"];
const CATEGORIES = ["General", "OBC", "SC", "ST", "EWS"];
const YEARS = ["1st Year", "2nd Year", "3rd Year", "4th Year", "Postgraduate", "Other"];

const EMPTY_FORM = {
  age: "", gender: "", state: "", district: "", category: "", income: "",
  college: "", university: "", course: "", year: "", cgpa: "",
  disability_status: false, minority_status: false,
};

export default function ProfileForm() {
  const { user, refreshProfile } = useAuth();
  const { toast } = useToast();
  const navigate = useNavigate();
  const [form, setForm] = useState(EMPTY_FORM);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (user?.profile_completed) {
      setForm({
        age: user.age ?? "", gender: user.gender ?? "", state: user.state ?? "",
        district: user.district ?? "", category: user.category ?? "", income: user.income ?? "",
        college: user.college ?? "", university: user.university ?? "", course: user.course ?? "",
        year: user.year ?? "", cgpa: user.cgpa ?? "",
        disability_status: !!user.disability_status, minority_status: !!user.minority_status,
      });
    }
  }, [user]);

  function update(field, value) {
    setForm((f) => ({ ...f, [field]: value }));
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const payload = {
        ...form,
        age: Number(form.age),
        income: Number(form.income),
        cgpa: Number(form.cgpa),
      };
      await studentsApi.createProfile(payload);
      await refreshProfile();
      toast({ title: "Profile saved", description: "We'll now match you to eligible schemes.", variant: "success" });
      navigate("/dashboard");
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl">
      <Card>
        <CardHeader>
          <CardTitle>{user?.profile_completed ? "Update Your Profile" : "Complete Your Profile"}</CardTitle>
          <CardDescription>
            This information is used to match you against scheme eligibility criteria — the more accurate, the better your matches.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-6">
            <fieldset className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <legend className="col-span-full mb-1 text-sm font-semibold text-foreground">Personal Details</legend>
              <div>
                <Label htmlFor="age" required>Age</Label>
                <Input id="age" type="number" min={15} max={100} required value={form.age} onChange={(e) => update("age", e.target.value)} />
              </div>
              <div>
                <Label htmlFor="gender" required>Gender</Label>
                <Select id="gender" required value={form.gender} onChange={(e) => update("gender", e.target.value)}>
                  <option value="">Select gender</option>
                  {GENDERS.map((g) => <option key={g} value={g}>{g[0].toUpperCase() + g.slice(1)}</option>)}
                </Select>
              </div>
              <div>
                <Label htmlFor="state" required>State</Label>
                <Input id="state" required value={form.state} onChange={(e) => update("state", e.target.value)} placeholder="e.g. Gujarat" />
              </div>
              <div>
                <Label htmlFor="district" required>District</Label>
                <Input id="district" required value={form.district} onChange={(e) => update("district", e.target.value)} placeholder="e.g. Ahmedabad" />
              </div>
              <div>
                <Label htmlFor="category" required>Category</Label>
                <Select id="category" required value={form.category} onChange={(e) => update("category", e.target.value)}>
                  <option value="">Select category</option>
                  {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
                </Select>
              </div>
              <div>
                <Label htmlFor="income" required>Annual Family Income (₹)</Label>
                <Input id="income" type="number" min={0} required value={form.income} onChange={(e) => update("income", e.target.value)} placeholder="e.g. 250000" />
              </div>
            </fieldset>

            <fieldset className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <legend className="col-span-full mb-1 text-sm font-semibold text-foreground">Education Details</legend>
              <div>
                <Label htmlFor="college" required>College</Label>
                <Input id="college" required value={form.college} onChange={(e) => update("college", e.target.value)} />
              </div>
              <div>
                <Label htmlFor="university" required>University</Label>
                <Input id="university" required value={form.university} onChange={(e) => update("university", e.target.value)} />
              </div>
              <div>
                <Label htmlFor="course" required>Course</Label>
                <Input id="course" required value={form.course} onChange={(e) => update("course", e.target.value)} placeholder="e.g. B.Tech Computer Engineering" />
              </div>
              <div>
                <Label htmlFor="year" required>Year of Study</Label>
                <Select id="year" required value={form.year} onChange={(e) => update("year", e.target.value)}>
                  <option value="">Select year</option>
                  {YEARS.map((y) => <option key={y} value={y}>{y}</option>)}
                </Select>
              </div>
              <div>
                <Label htmlFor="cgpa" required>CGPA (0-10)</Label>
                <Input id="cgpa" type="number" min={0} max={10} step="0.01" required value={form.cgpa} onChange={(e) => update("cgpa", e.target.value)} />
              </div>
            </fieldset>

            <fieldset className="space-y-3">
              <legend className="mb-1 text-sm font-semibold text-foreground">Additional Information</legend>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={form.disability_status} onChange={(e) => update("disability_status", e.target.checked)} className="h-4 w-4 rounded border-input" />
                I have a disability status certificate
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={form.minority_status} onChange={(e) => update("minority_status", e.target.checked)} className="h-4 w-4 rounded border-input" />
                I belong to a recognized minority community
              </label>
            </fieldset>

            {error && <p className="text-sm text-destructive">{error}</p>}
            <Button type="submit" loading={loading} className="w-full sm:w-auto">Save Profile</Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
