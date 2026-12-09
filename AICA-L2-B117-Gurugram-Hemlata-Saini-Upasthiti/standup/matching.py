"""
Who is "Deepak"? Matching a name written in chat to one employee.

Chat files name people without an Employee ID, often by first name only, and two or
three employees can share a name. The matcher therefore uses everything it knows
about the post (see docs/name_matching.md):

1. Candidates — every employee whose name fits what was written:
   exact name · saved alias · name learnt for this poster · first name alone ·
   first + last name · all written words inside the full name (or the other way
   round) · close spelling (fuzzy).
2. Score each candidate (0–100+):
   base score for how well the name fits, then
   + poster is the candidate's Team Leader or Reporting Manager   (+25)
   + the poster is the candidate (self-post or own line)          (+30)
   + the post's project / team line names the candidate's team (+15) or project (+8)
   + other people in the same post share the candidate's team / leader (up to +10)
   + the operator chose this employee before for this poster + name (+40)
   − not on the rolls on the post date                             (−60)
3. Decide: a clear winner (score ≥ 70 — 80 when only the first name fits — and at least
   15 ahead of the next) is matched automatically; otherwise the operator chooses.
   No candidate → "Unmatched".
"""
from __future__ import annotations

from dataclasses import dataclass, field

from rapidfuzz import fuzz

from masters.models import Employee, EmployeeAlias
from masters.validators import name_key

AUTO_MIN = 70
AUTO_MARGIN = 15

# Words written in several ways in chat
SYNONYMS = {"md": "mohd", "mohd": "mohd", "mohammad": "mohd", "mohammed": "mohd", "muhammad": "mohd",
            "mohamed": "mohd", "mohammd": "mohd"}


def tokens(name: str) -> list:
    """'Gunashree B V' → ['gunashree', 'bv']; 'Md. Mohsin' → ['mohd', 'mohsin']."""
    parts = name_key(name).split()
    out = []
    for p in parts:
        p = SYNONYMS.get(p, p)
        if len(p) == 1 and out and len(out[-1]) <= 2 and out[-1].isalpha() and out[-1] not in SYNONYMS.values():
            out[-1] += p                    # join initials: "b v" → "bv"
        else:
            out.append(p)
    return out


def key(name: str) -> str:
    return " ".join(tokens(name))


def same_person_name(a: str, b: str) -> bool:
    """Loose test used for the poster: 'Rudra Rej' ~ 'Rudra Prasad Rej', 'Suhasinee' ~ 'Suhasinee Gupta'."""
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return False
    if ta == tb:
        return True
    if ta[0] != tb[0]:
        return False
    short, long_ = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    return all(t in long_ for t in short) and (len(short) >= 2 or len(long_) <= 3)


@dataclass
class Candidate:
    employee: Employee
    base: int
    how: str
    score: int = 0
    why: list = field(default_factory=list)

    def as_dict(self):
        e = self.employee
        return {"id": e.pk, "employee_id": e.employee_id, "name": e.name, "score": self.score,
                "why": ", ".join([self.how] + self.why),
                "project": str(e.project or ""), "team": str(e.team or ""),
                "tl": e.team_leader.name if e.team_leader_id else ""}


@dataclass
class Match:
    state: str                     # auto | choose | unmatched
    employee: Employee | None
    confidence: int
    why: str
    candidates: list               # Candidate, best first


class Matcher:
    """Built once per import: loads the company's employees, aliases and learnt names."""

    def __init__(self, company):
        from .models import PosterAlias
        self.company = company
        self.employees = list(Employee.objects.filter(company=company)
                              .select_related("project", "team", "team_leader", "reporting_manager")
                              .prefetch_related("other_projects"))
        self.by_pk = {e.pk: e for e in self.employees}
        self.tok = {e.pk: tokens(e.name) for e in self.employees}
        self.by_key = {}
        for e in self.employees:
            self.by_key.setdefault(" ".join(self.tok[e.pk]), []).append(e)
        self.aliases = {}
        for a in EmployeeAlias.objects.filter(company=company):
            self.aliases.setdefault(key(a.alias), set()).add(a.employee_id)
        self.learnt = {}
        for pa in PosterAlias.objects.filter(company=company):
            self.learnt.setdefault((pa.poster_key, pa.alias_key), []).append((pa.project_key, pa.employee_id))

    # ------------------------------------------------------------ step 1: candidates
    def candidates(self, written: str) -> dict:
        """{employee pk: Candidate} with a base score for how well the name fits."""
        wt = tokens(written)
        wk = " ".join(wt)
        found = {}

        def add(e, base, how):
            if e.pk not in found or found[e.pk].base < base:
                found[e.pk] = Candidate(e, base, how)

        if not wt:
            return found
        for e in self.by_key.get(wk, []):
            add(e, 100, "exact name")
        for pk in self.aliases.get(wk, ()):
            if pk in self.by_pk:
                add(self.by_pk[pk], 95, "saved alias")
        for e in self.employees:
            et = self.tok[e.pk]
            if not et or e.pk in found and found[e.pk].base >= 95:
                continue
            if len(wt) == 1:
                if wt[0] == et[0]:
                    add(e, 60, "first name")
                elif len(wt[0]) > 3 and wt[0] in et[1:]:
                    add(e, 35, "one word of the name")
            else:
                if all(t in et for t in wt) and wt[0] == et[0]:
                    add(e, 88 if len(wt) >= 2 else 70, "first name + surname")
                elif all(t in wt for t in et) and et[0] == wt[0] and len(et) >= 2:
                    add(e, 85, "full name inside the written name")
                elif wt[0] == et[0] and wt[-1] == et[-1]:
                    add(e, 85, "first + last name")
            ratio = fuzz.token_sort_ratio(wk, " ".join(et))
            if ratio >= 85:
                add(e, int(ratio * 0.85), f"similar spelling ({int(ratio)}%)")
            elif len(wt) >= 2 and fuzz.ratio(wk, " ".join(et[:len(wt)])) >= 88 and wt[0][:3] == et[0][:3]:
                add(e, 65, "similar spelling")
        return found

    # ------------------------------------------------------------ step 2: context
    def score(self, cands: dict, *, poster: str, project: str, date, teammates=(), is_self=False):
        proj = (project or "").lower()
        for c in cands.values():
            e = c.employee
            c.score, c.why = c.base, []
            if e.team_leader_id and same_person_name(poster, e.team_leader.name):
                c.score += 25
                c.why.append("poster is their team leader")
            elif e.reporting_manager_id and same_person_name(poster, e.reporting_manager.name):
                c.score += 25
                c.why.append("poster is their reporting manager")
            if same_person_name(poster, e.name):
                c.score += 30
                c.why.append("self-post" if is_self else "poster's own line")
            hit = self._project_hit(e, proj) if proj else ""
            if hit == "team":
                c.score += 15
                c.why.append("team named in the post")
            elif hit == "project":
                c.score += 8
                c.why.append("project named in the post")
            if teammates:
                same = sum(1 for t in teammates if t is not None and t.pk != e.pk and (
                    (t.team_leader_id and t.team_leader_id == e.team_leader_id) or (t.team_id and t.team_id == e.team_id)))
                if same:
                    bonus = min(10, round(10 * same / max(1, len(teammates))) + 2)
                    c.score += bonus
                    c.why.append(f"{same} teammate{'s' if same > 1 else ''} in the same post")
            if date and not e.is_active_on(date):
                c.score -= 60
                c.why.append("not on the rolls that day")

    @staticmethod
    def _hit(name, proj):
        n = (name or "").lower().strip()
        return len(n) >= 3 and (n in proj or fuzz.partial_ratio(n, proj) >= 92)

    def _project_hit(self, e, proj: str) -> str:
        """'team' if the post's project line names the candidate's team, 'project' for the project, else ''."""
        if e.team and self._hit(e.team.name, proj):
            return "team"
        for p in [e.project] + list(e.other_projects.all()):
            if p and (self._hit(p.name, proj) or self._hit(p.full_name, proj)):
                return "project"
        return ""

    def learnt_bonus(self, cands: dict, written: str, poster: str, project: str):
        """+40 for the employee the operator chose before for this poster and name."""
        entries = self.learnt.get((key(poster), key(written)), [])
        pk_proj = key(project)
        for proj_key, pk in entries:
            if pk not in self.by_pk:
                continue
            if pk not in cands:
                cands[pk] = Candidate(self.by_pk[pk], 60, "chosen before for this poster")
            c = cands[pk]
            if not proj_key or proj_key == pk_proj:
                c.score += 40
                c.why.append("chosen before for this poster" + (" and project" if proj_key else ""))
            else:
                c.score += 20
                c.why.append("chosen before for this poster (other project line)")

    # ------------------------------------------------------------ step 3: decide
    @staticmethod
    def decide(cands: dict) -> Match:
        ranked = sorted(cands.values(), key=lambda c: (-c.score, c.employee.name))
        if not ranked:
            return Match("unmatched", None, 0, "No employee with this name", [])
        best = ranked[0]
        second = ranked[1].score if len(ranked) > 1 else -999
        why = ", ".join([best.how] + best.why)
        # a first name alone needs a real link (team leader, self, learnt) to be matched automatically
        needed = AUTO_MIN + (10 if best.base <= 60 else 0)
        active = "not on the rolls that day" not in best.why
        if active and best.score >= needed and best.score - second >= AUTO_MARGIN:
            return Match("auto", best.employee, min(100, best.score), why, ranked[:6])
        return Match("choose", None, max(0, min(100, best.score)), why, ranked[:6])

    def match(self, written, *, poster, project, date, teammates=(), is_self=False) -> Match:
        cands = self.candidates(written)
        self.score(cands, poster=poster, project=project, date=date, teammates=teammates, is_self=is_self)
        self.learnt_bonus(cands, written, poster, project)
        return self.decide(cands)

    def match_post(self, names, *, poster, project, date, self_flags=None):
        """
        Match every name in one post. Two passes: the first finds the obvious people,
        the second uses them as teammates to settle the doubtful ones.
        """
        self_flags = self_flags or [False] * len(names)
        first = [self.match(n, poster=poster, project=project, date=date, is_self=s) for n, s in zip(names, self_flags)]
        mates = [m.employee for m in first if m.state == "auto"]
        out = []
        for n, s, m in zip(names, self_flags, first):
            if m.state == "auto" or not mates:
                out.append(m)
            else:
                out.append(self.match(n, poster=poster, project=project, date=date, teammates=mates, is_self=s))
        return out

    def resolve_poster(self, poster: str, date):
        """The poster's own employee record, if it can be told apart."""
        cands = self.candidates(poster)
        leaders = {e.team_leader_id for e in self.employees} | {e.reporting_manager_id for e in self.employees}
        for c in cands.values():
            c.score = c.base + (15 if c.employee.pk in leaders else 0)
            if date and not c.employee.is_active_on(date):
                c.score -= 60
        m = self.decide(cands)
        return m.employee if m.state == "auto" else None
