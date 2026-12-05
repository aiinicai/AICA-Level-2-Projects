# How Drishti was built

Drishti was written by a practising chartered accountant with no programming
background, working with Claude as the engineer. This note is about the method,
because for an AI project the method is the interesting part.

## The shape of the work

Nobody wrote a specification. The system was built one real problem at a time,
in the order the firm hit them:

> "The tasks we generate in Kartavya are not getting connected with engagements."
>
> "The documents are kept as notes on a notepad; they should be properly
> formatted with the letterhead in a Word document."
>
> "After clicking the button, some data or attachment should be taken from the
> delegated user as proof that the work was actually done."

Each of those is a sentence a partner would say to a colleague. Each became a
database migration and a screen, usually within the hour. The brief was always
the problem, never the solution — and the design argument that followed was
where most of the value was.

## What the division of labour actually looked like

| The CA brought | Claude brought |
| --- | --- |
| What the firm does and why | How to make a database enforce it |
| Which rules are real and which are habit | Where a rule has to live to be a rule |
| The judgement calls | The consequences of each option, before the call |
| The authority to say no | The discipline to say "that will not hold" |

The second row is the one that mattered most. Several of the design decisions
in this system came from the AI pushing back, and several came from the
partner overruling it. Three examples:

**The doer must be a named person.** The first design let a step be addressed
by *role* or by *relationship to the client* — "whoever is the client's
manager" — which is more maintainable. The partner rejected it: in a firm,
accountability that is not attached to a name is not accountability. That
forced a redesign, and it was the right call.

**Billing moved out, then back out again.** Invoicing was designed into
Drishti, then pulled: the firm already runs Zoho Books, and a half-built
invoice module competing with a working one helps nobody. Deferred, not
deleted.

**The client master was nearly destroyed.** A request to "replace the old
client list with this new one" would, taken literally, have dropped 83 real
clients absent from the new file, destroyed 463 groups, and changed every
permanent client code. The script that was written instead merged, flagged,
and preserved. The lesson generalises: *the dangerous instruction is the one
that sounds simple.*

## The habits that made it work

**Everything is reversible and everything is checked.** Every database script
is idempotent and ends with a verification query that returns actual numbers,
because "Success. No rows returned" is indistinguishable from "nothing
happened". More than once that is exactly what had happened.

**The database is the backstop, not the screen.** The temptation when working
fast is to validate in JavaScript, because it is one line. Every such rule was
eventually moved into a trigger or a policy. The browser is where you are
*helped*; the database is where you are *stopped*.

**Plain language in the code.** The comments in these SQL files explain *why*,
in sentences a partner can read. That is deliberate. The firm's institutional
memory is in this repository, and in five years the reasoning will matter more
than the syntax.

**Assume the first answer is wrong about the data.** Two "duplicate" documents
turned out to differ by financial year. A "test" record matched a real client's
name. A list that looked complete was silently truncated at exactly 1,000 rows
by a default nobody had read. Every one of those was caught by looking at the
data before acting on it, and every one would have been a quiet corruption.

## What it cost, and what it did not

The system covers client master, engagements, delegation with scoring, audit
methodology, document generation, a configurable workflow engine, file
evidence, an activity trail, role-based access and a reminder engine. It was
built in evenings and weekends over a few months, by one person who cannot
write code.

That is the honest headline. Here is the honest caveat: **building the system
was the easy part.** A firm adopting a new way of working is a people problem,
and no amount of engineering substitutes for it. The binding constraint was
never the software.

## If you are a professional thinking of doing this

- Bring the domain. It is the part that cannot be generated.
- Insist on understanding every change before it is applied. If the
  explanation does not make sense to you, it is not ready.
- Make it verify itself. Trust the numbers it reports back, not the
  reassurance.
- Expect to be argued with, and argue back. The useful collaborator is not the
  one that agrees.

---

*Built with Claude (Anthropic). CA Rajev Harlalka, R Harlalka & Co.,
Chartered Accountants, Kolkata.*
