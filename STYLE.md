# Coding Style

This is the standard for code, documentation, and tests in this repository, and the reasons behind it. It's for anyone writing or reviewing code here, person or AI. The short version:

- **Keep it simple**, and use a well-established library before writing your own.
- **Write down the intent.** Every docstring or doc comment is a specification a newcomer could implement the code from, comments explain why, and names say exactly what a value is.
- **Tests say why they exist**, follow Arrange-Act-Assert with every step explained, and check results worked out independently of the code.
- **Report honestly.** A test that was written isn't evidence that it ran, and a check that couldn't run never counts as a pass.

The standard is stricter than most projects' because most of the code here is written by AI assistants and reviewed by a person; [Why the standard is higher](#why-the-standard-is-higher) explains how that changes what good code needs. It was developed in [python-text-tools](https://github.com/JJoeFowler/python-text-tools), and some of the lessons below come from there.

## How this standard is organized

This file holds the rules that apply in every language: how to document, name, structure, and test code. Each language then has its own file for what only applies there, such as docstring layout, type checking, formatting, and the test framework:

- [Content](docs/style/content.md), for the writing and notes in `content/`, and the Markdown rules every file follows

Read this file first, then the file for the language you're working in. A rule lives in one place only: the language files link back here rather than repeating it. Every repository built from the maintainer's template has this file and the guide for each language it uses; a language added later brings its guide with it, so the standard is the same everywhere.

Each language file follows its community's best practice, which isn't always the same as common practice: it's what the language's authoritative guides and careful engineers aim for, not just what most code happens to do. Each one opens with "The baseline", the conventions any contributor will already recognize, and then "Going the extra mile", the rules that go further than most projects ask. Both are required here, but they're different in kind: the baseline is the ecosystem's own convention, while the extra mile is this project's house standard, stricter than most projects need, chosen because most of the code here is written by AI assistants and reviewed by a person. Neither part claims that other projects' choices are wrong. Apply the house standard to what you write or change, in proportion to it: a typo fix doesn't oblige anyone to document every function it passes.

The last section, [This repository](#this-repository), adds the rules specific to this repository; everything before it applies to any of the maintainer's repositories.

## Before anything else: keep it simple

**Write the simplest code that meets the contract, and make every piece of complexity justify itself.** Before building something, ask: does a well-established library already do this? Is there a simpler design that keeps the same promise? Is this guarding against a problem a real user could actually hit? A careful standard of documentation is no reason to write more code: well-documented complexity is still complexity, and every extra line is another place for a mistake to hide.

**Use an established library before writing your own.** If a well-established library with an acceptable license (see [Licenses](CONTRIBUTING.md#licenses)) already does what's needed, use it rather than re-implementing it. Write your own only when nothing suitable exists: nothing with an acceptable license, or nothing maintained well enough. A good but unmaintained project can also be forked. Check this before any design is written, not after the code exists.

**When a library has a bug,** first confirm it really is one, against the specification or a reference implementation, not just against another library. Then search the project's issues to see whether it's already reported; if it isn't, draft a report for the maintainer to file. Work around it in this repository's code with the simplest safe behavior, usually refusing the affected case, and test that behavior. Add a small canary test that shows the library still has the bug and fails once an upgrade fixes it, so the workaround can go; each language file says how. Versions stay pinned in the lockfiles, so upgrades are deliberate.

**Reviews keep the same sense of proportion.** A reviewer, human or AI, can always find another edge case; that alone doesn't make it worth fixing. Fix what a real user could realistically hit, and raise anything elaborate beyond that as a question, not a required fix. As one review in python-text-tools put it: we're building a Markdown utility, not applying for NASA flight certification. The one exception is code that defends against deliberate attack, where a realistic attack counts as something a real user could hit.

Ask the question again after each round of review, not just at the start. When review keeps finding new failures in the same part of the code, that usually means the design is too complicated, not that one more fix is needed. python-text-tools learned it the hard way: its first tool grew a hand-written Markdown parser, a long file-safety layer, and a checker for test comments, each documented in detail, before anyone asked whether a library already did the parsing. It did.

## Why the standard is higher

Most of the code here is written by AI assistants and reviewed by a person. That changes what good code needs to be.

When a person writes code, the reasoning behind it lives in their head, and you can ask them. When an AI writes it, nobody holds that reasoning afterward: if it isn't written down, it's gone. AI also produces a great deal of code quickly, and code that looks clean can still hide a subtle mistake. Code that seems easy to read but is thinly documented is the most dangerous kind, because a reviewer can skim straight past the one line that matters, unless they spend a long time working out what it really does.

So the documentation here has a specific job: **it states what the code is meant to do, and why, in enough detail that a reviewer can compare the intent with the code.** Where the two disagree, there's a bug, either in the code or in the AI's understanding of the task. Checking "does this match what it says?" is much faster than reverse-engineering what the code does, and it catches the mistakes that matter.

The same documentation helps AI reviewers. An AI checking code against its stated intent finds real problems; an AI guessing at the intent tends to "fix" things that were deliberate.

## The first rule: say more than the name does

**Documentation must always tell the reader something they couldn't get from the name alone.** A docstring or comment that restates the name of a function, class, property, test, or variable in other words fails review, however correct it is. There is always more to say: why this exists, why it's done this way, what it protects against, and what would go wrong without it.

For example, a test named `test_to_fixed_with_exact_halfway_value_rounds_up` with the docstring "Rounds a halfway value up" says nothing new. The useful docstring explains why it matters: Python's own formatting rounds an exact tie to the even digit, JavaScript rounds it up, and the two agree on every other value, so only ties like 2.5 or 0.125 expose the difference. Those are exactly the round numbers charts use for labels, so a mistake here shows up as a chart labeled "12%" in one language and "13%" in the other.

This applies everywhere below: to docstrings, doc comments, comments, and every Arrange, Act, and Assert comment in a test.

## Documentation is a specification

Every module, type, and function has a docstring or doc comment, including private helpers, nested functions, constants whose meaning isn't obvious, and tests. Each language file says which form it takes.

**The test:** give only the documentation to a capable developer, or an AI, who has never seen this codebase, and ask them to implement it. What they build should work here: a reasonable approximation, close enough in behavior, though not necessarily identical code. That includes everything they couldn't possibly guess on their own: "we do it this way, not the obvious way, because of X."

**The summary and the description carry the contract.** Parameter, return, and exception sections support it, but a crucial behavior must never be stated only there, because they're the parts readers skim.

**Write the specification from the intended behavior, not from the code.** Derive it from the spec, the package's README, the contracts of the code around it, and the maintainer's decisions, and describe the behavior that should stay true if the implementation were replaced. Don't write it by reading the finished code and explaining why that code is right: a docstring and its code can agree with each other and still both be wrong. That is exactly how python-text-tools' first unwrap-markdown draft went wrong. Its docstrings confidently explained code that joined lines it must never join, and only an independent check against real inputs showed it.

**State what the caller must establish.** When a function relies on its caller for context, say what that precondition is and who establishes it, and distinguish what the function recognizes from what the caller may conclude. For example, finding a key in a user's settings file doesn't establish that the program may act on it: only the list of settings the program supports does. Say what happens when the precondition can't be established: reject the input, keep it unchanged, or report a failure.

How much documentation needs depends on the code. A simple helper may pass the test in two lines. Something subtle may need several paragraphs. Go through this list and cover whatever applies:

- **purpose:** what it's for, who calls it, and why it exists, not only what it does;
- **inputs:** what each argument means, its units or format, which values are valid, and what's checked;
- **defaults and special values:** what a default is, and any sentinel value such as an empty string or `-1` that means something;
- **boundaries:** whether each end of a range is included or excluded, and for times, which time zone;
- **order:** what order results come in, how ties are broken, and what happens to duplicates;
- **missing and empty:** how a missing value differs from an empty one, in both input and output;
- **output:** what it returns, and what it changes outside itself, such as files or shared state;
- **ownership:** who creates, closes, or cleans up each resource involved;
- **failure:** the errors it raises and when, including important ones that pass through from code it calls, and any retry or fallback, with when it gives up;
- **time and concurrency:** whether it waits, can be cancelled, or may run alongside other calls, and what it guarantees then;
- **configuration:** any setting that changes its behavior;
- **its traps:** when the obvious implementation would be wrong, what that obvious version is, why it fails, and what the failure looks like.

A trap worth stating in general: **a guess that only seems to err on the safe side can still be unsafe.** If one decision feeds the next, an over-broad guess changes how everything after it is read. When untrusted input chooses what code may touch, blocking a list of dangerous names looks safe, but it only blocks the names someone thought of; one more, such as a path to `constructor` in JavaScript, reaches the host language's own `Function`. Allowing a list of known-safe names is what's actually safe.

The traps matter most, because they're invisible in the code. A Python example: looping over a Django queryset and reading a related field on each row looks perfectly clean, but it sends a separate database query for every row, and one page can become thousands of queries. The fix, `select_related`, looks like needless complication to anyone who doesn't know why it's there. Without a note saying so, a reviewer, human or AI, will "simplify" it straight back into the bug.

**Explain the tools the code relies on.** When code depends on how a library, a protocol, or the language itself behaves in a way a reader wouldn't know, such as how a database reports a particular error or what a serializer does with a missing field, say so in the documentation, so it stands on its own.

**Keep what's already known.** When rewriting or moving code, carry its useful documentation and comments with it, including the reasons behind past fixes, rather than replacing them with a shorter, more general sentence. Check an old claim before copying it; if it's no longer true, correct it rather than dropping the reasoning.

**If documentation and the code disagree, that's a bug.** Fix whichever is wrong, in the same commit. Documentation that has drifted from its code is worse than none, because it misleads.

## Comments explain why

Comments capture intent: why the code is written this way, what it's protecting against, and what would break if it were changed. That's the one thing a reader can't get from the code itself.

- **Explain decisions.** Wherever there was a choice and the reason isn't obvious, say why this way, which failure it prevents, and why the simpler-looking alternative is wrong.
- **Explain language idioms a newcomer wouldn't recognize**, and any regular expression. Assume the reader knows programming, but not every corner of the language; each language file lists the usual suspects.
- **Put the comment next to the statement it explains**, not in a block at the top of the function, so the two stay together when the code changes.
- **Don't narrate.** A comment like "add one to the count" repeats the code and adds nothing.
- **Never defend an unsafe assumption by asserting that the code is safe.** If the reason isn't established, say that the behavior is a heuristic or an open limitation, and raise it with the maintainer.

## Names say what things are

**Use full, descriptive names** for everything we name ourselves: `markdown_file_path`, not `fp`; `line_number`, not `i`; `parsed_arguments`, not `args`. Don't abbreviate words to save typing, even where code in that language commonly does.

**Ask what the name leaves out.** Generic words such as `result`, `data`, `item`, `value`, `record`, `response`, `before`, `after`, `expected`, and `actual` usually make the reader study the whole function before a line makes sense. For each one ask: the result of what? Before what? The response to which request? Expected by whom, for which case? Then name the answer: `formatted_label`, `settings_before_restart`, `rendered_page_after_reload`, `expected_rounded_percentage`. This is a judgment made in context, not a list of banned words: a short name is fine where the scope is a couple of lines and nothing else could be meant.

**Name a caught exception after its type**, such as `value_error` or `range_error` rather than `e` or `err`, so the handler reads as what it handles. Each language file shows the form.

**A name identifies the value's role where it's used.** Don't swap a meaningful short word for a longer phrase just for length. Name a heuristic as a heuristic: `looks_like_block_start`, not `is_block_start`, if that's all it can establish.

**Names we don't control stay as they are**: each language's own names, such as `__init__` or `toFixed`; test-framework names, such as `tmp_path`; other libraries' parameters; names kept on purpose from code that was ported, which say so in a comment; and established technical terms, such as UTF-8, SVG, and NaN.

**The same care applies to tests:** test data, helper parameters, and fixtures need names that say what role they play in the scenario.

**Folders** use lowercase with dashes. File names follow each language's convention, in its own file. Conventional names such as `.github/`, `README.md`, and `CONTRIBUTING.md` stay as they are.

## Constants at the right scope

**Name values that carry meaning**: thresholds, limits, configuration keys, protocol names, and any number whose purpose isn't obvious where it's used. Put each where its users can see it:

- a value used in one function is a local constant there;
- a value shared by one class or module is a constant at the top of it;
- a value shared across modules goes in a constants module, grouped by purpose, never a catch-all.

Don't create a constant for every string or punctuation mark: a human-readable message can stay inline. In tests, a literal expected value can stay literal, because hiding it behind a constant or a calculation weakens the check (see [Tests](#tests)).

## Readable code

- **Separate logical steps with blank lines**, and keep related lines together, so the shape of a function shows at a glance.
- **Extract a named helper** when a few lines form an operation that can be understood on its own; the name and its docstring then explain that step once.
- **Give each module and type one clear responsibility.** Watch for functions that keep growing, long lists of parameters passed through several layers, and a top-level function that does everything itself; prefer a few small collaborators with clear jobs.
- **Prefer a plain loop to a dense expression** when the expression would hide the order of checks or what a failure means.
- **Group new code by responsibility**, in folders and modules named for what they hold, but don't create empty folders or one-file folders just for symmetry.

## Reuse, without erasing differences

**Look for existing code before writing new code.** Search by what the code does, not only by its name: copied code is often renamed or slightly edited, so a name search misses it. Reuse a suitable existing helper rather than adding another.

**Before sharing two pieces of code, compare their contracts**, not just their shape: defaults and special values, ordering, time handling, failure and retry behavior, what they log, how they're synchronized, who owns their resources, and how fast they need to be. Code that looks alike but promises different things isn't duplication, and merging it changes behavior.

- **Don't add flags to force two things to share code.** A helper with a handful of switches is usually two helpers pretending to be one.
- **Put shared code in the narrowest place that serves all its users**, under a name that says what it does. A general "utilities" module turns into a dumping ground.
- **When reuse would mean a wider change**, such as altering a public API, explain the issue and propose the boundary before making the change. An undecided candidate is recorded as undecided, not declared distinct.

## Porting and conversion

When code is ported from another language or converted from an older version, the original is the specification:

- **Read the actual original**, at the exact version being ported, together with its callers and configuration. Don't work from memory, an old plan, or a summary.
- **Preserve its behavior**: validation, defaults, boundaries, ordering and tie-breaking, missing and empty handling, errors, retries, and diagnostics. Don't swap in a cleaner algorithm, add sorting, or "fix" a quirk just because the new version would look better.
- **Keep the correspondence visible.** Keep the original's names and decomposition where they still make sense, so a reader can put the two side by side; say in a comment or docstring which part of the original each piece corresponds to.
- **Document every deliberate difference**, with the reason, where the reader of the new code will see it.
- **Carry the original's documentation and comments over**, checked and translated, as [Keep what's already known](#documentation-is-a-specification) describes.

## Errors and failures

- **Raise specific errors with useful messages**: what was wrong, and the value involved where it isn't private.
- **Keep the original error.** When one error leads to another, chain them, and when re-raising, keep the original's type and stack, so the cause isn't lost.
- **Never turn a failure into an empty success.** Invalid, incomplete, or unreadable input must produce an error, not an empty result that looks like "nothing found".
- **Catch only what you can handle.** A broad catch belongs only at a boundary, such as a command-line entry point, where it reports the failure and exits with a documented code.

## Tests

Tests follow the same standard, and more, so that a reviewer can tell at a glance whether a test checks something sensible, and why it exists, without working through how it does it.

**Test names say what's tested, under what condition, and what's expected.** Each language file gives the exact form; in Python it's `test_<what>_<condition>_<expected result>`, for example `test_to_fixed_with_exact_halfway_value_rounds_up`. Name the condition specifically: "with an exact halfway value", not "with valid input". Long names are fine; they read as sentences.

**Every test docstring says why the test exists.** Not what it does, which the name already says, but why the behavior matters, what would go wrong for the user if it broke, and why this particular case was chosen over others. Explain where literal values, boundaries, and tolerances come from when that isn't obvious, and say what a passing test does and doesn't establish. Fixtures, helpers, and test data get the same documentation as the tests that use them.

### Arrange, Act, Assert

**Each test follows Arrange-Act-Assert, and every section has its own comment explaining what it does and why. Always.** A bare `Arrange`, `Act`, or `Assert` label never passes review, however simple the step; there is no "this one is obvious" exception. Each comment says:

- **Arrange:** what the input and starting state are, and why this input: what makes it a good test of the behavior.
- **Act:** what is being exercised, and in which mode or with which options, and why those.
- **Assert:** what is checked, and why that result proves the behavior.

**A label with words after it is still not an explanation.** "Act: call the function" and "Act: use the default options" fail review even when the next statement is obvious. Say why the test exercises this entry point and mode, which part of the contract it isolates, and why a failure here would mean something. For Arrange, name the property of the input that makes it a good test, and why a simpler input wouldn't expose the same defect. For Assert, say what the observations establish and which plausible wrong implementation they rule out. Never claim an assertion proves something it doesn't observe. The documentation must be accurate before the test runs, not rationalized afterward.

Even the simplest test gets this. For a test whose input is `2.5`, not "Arrange", but something like "Arrange: the smallest exact tie, a value with one binary fraction digit, so that the only thing that can go wrong is the tie rule itself."

```python
def test_to_fixed_with_exact_halfway_value_rounds_up() -> None:
    """A value exactly halfway between two results rounds to the larger one.

    JavaScript's toFixed picks the larger of two equally near results, while
    Python's own formatting picks the even one. They disagree only on exact
    ties, which is why ordinary values never reveal the difference, but ties
    such as 12.5 are exactly the round numbers charts print as labels. If
    this broke, the Python package would label a slice "12%" where every
    browser, and the TypeScript package, shows "13%".
    """
    # Arrange: 12.5 is stored exactly as a double, so it is a true tie, and
    # its even neighbor (12) differs from the larger one (13), so the two
    # rounding rules give different answers.
    halfway_value = 12.5

    # Act: format it with no decimal places, the way a percentage label is
    # usually written, through the same function the chart labels use.
    formatted_label = number_to_fixed(halfway_value, fraction_digits=0)

    # Assert: the larger neighbor, which rules out Python's tie-to-even
    # formatting, the plausible wrong implementation, since it gives "12".
    assert formatted_label == "13"
```

- **Layout.** The code a comment introduces starts on the line right after it. Leave a blank line between meaningful groups within a section, and between sections, but not automatically after every label or every statement.
- **The comments' length follows the test's subtlety**, but no comment is ever just a label.
- **One behavior and one Act per test**, so a failure points at one cause. "One Act" means one scenario, not literally one call: filling a cache and then reading it, or advancing a controlled clock between two calls, is one documented sequence. Arrange may call the code under test to set up a precondition, as when testing that a second run changes nothing; only the operation being judged belongs in Act. Several asserts may describe one outcome. When an exception is the expected result and the framework has to wrap the call, label that section "Act and Assert" and explain the expected exception.

### Choosing cases

- **Choose tests by the behavior they protect and the risk**: a representative success, realistic failures, missing, empty, and boundary values, and any regression that has actually happened.
- **Parametrize only when the inputs vary and the behavior is the same.** Give each case a descriptive id, and put a comment above the table saying what the cases have in common and why each is there; a comment beside a row is fine where one case needs its own explanation. Each case still has an explained Arrange, Act, and Assert. Cases that protect different rules or different failures are separate tests, not rows of one table. Never use a loop inside one test to run cases the test runner can't see separately.
- **Pair protection tests with positive controls.** A test that something is left unchanged is easy to pass by doing nothing at all. Next to it, test that the ordinary case nearby still works.
- **Don't write tests that only execute code**, check that a mock was created, or restate trivial mechanics. Checking a call to a dependency is right only when the routing, arguments, or order of calls is itself part of the contract.

### Expectations and assertions

- **Expected values are worked out independently of the code**, from the spec, a reference implementation, or by hand, and written as literals. Never compute an expectation by repeating the algorithm under test, and never paste in whatever the code produced. For a conversion in both directions, such as a mapping between two formats, check each direction against literal values; a round trip alone can hide two matching mistakes.
- **An assertion must tell the right implementation from the plausible wrong one** named in the docstring. If a test claims to isolate one safeguard, arrange the input so the other safeguards would let a wrong implementation through. A test of a helper establishes the helper's behavior, not its callers'; test the public boundary too when errors, output, or side effects can be lost there.
- **Be exact about what equality means.** Distinguish the same object from an equal value from an equal structure. Check order when order is part of the contract, and don't when it isn't. Check the exact error type when the contract names it, since most frameworks also accept subclasses. Keep missing versus empty, duplicate counts, time zones, and NaN explicit. Use a tolerance only where the behavior allows approximation, and say why.

### Reliable tests

- **Tests are fast, isolated, and deterministic**, and pass in any order. They never depend on the current time, the network, or files outside the test's own temporary space. Use a controlled clock instead of the system time, and wait on a signal instead of sleeping.
- **Isolate shared state.** Anything a test changes that other tests can see, such as environment variables, logging configuration, or a module-level setting, is restored afterward by the framework's own mechanism, never by hoping tests run in a favorable order.
- **Fix bugs test first.** Write a test that fails because of the bug, run it and see it fail, then fix the code and see it pass. A test written after the fix may never have caught the bug at all.
- **Every review finding that describes behavior gets its own test.** Its docstring, or the comment on its table row, names the finding (such as "third review, finding 5"), says what the reviewer found, and says what the test breaks on: the exact wrong output it catches. Run it and record it failing before the fix, and passing after. Only say a test failed first if it was actually run and seen to fail; a test that already passed when written, such as a positive control or a guard on behavior that already worked, says so instead. When a finding is declined rather than fixed, say why in the response to the review, not with a test.
- **Before changing an expectation, decide which is wrong**, the requirement or the code. Update the name, docstring, cases, and assertions together.
- **Never delete, skip, weaken, or relabel a test to make it pass.**

### Evidence

- **A test that was written isn't evidence that it ran.** Report exactly which tests ran, which passed, which failed, and which were skipped, and why.
- **Coverage finds gaps; it isn't a goal.** Use it to find behavior nothing tests yet, then write tests for the behavior that matters. Running every line isn't the same as testing every branch, and neither proves the assertions are right. Never chase a percentage with tests that check nothing, or with exclusions and weakened assertions.

## Tools, warnings, and formatting

- **Each language uses its standard formatter at the formatter's default settings**, including line width, so the code looks the way that language's developers expect; each language file names the formatter and the width. Don't fight the formatter by hand.
- **Types are checked in the strictest standard mode** the language's checker offers.
- **Fix every warning at its source.** A suppression is a last resort: it must be as narrow as possible, name the exact rule, and say why it's needed. Never turn a rule off for a whole package, or change formatting settings, to avoid fixing code.
- **Text files use LF line endings and UTF-8**, so every operating system sees the same bytes and diffs stay clean; [CONTRIBUTING.md](CONTRIBUTING.md#documentation-markdown-and-line-endings) has the details.

## What's enforced, and what's reviewed

- **Enforced in part by the checks:** formatting, linting, type checking, and the tests, as each language file lists. These checks are necessary, but they don't enforce the standard: passing them doesn't show that every private or nested function is documented, or that any documentation or comment is any good.
- **Enforced in review:** every rule above, for every module, type, function, nested helper, and test. Reviewers check each docstring and doc comment against the implementation test, the spec, and the package's contract, each comment for its reason, each name for clarity, and each Arrange, Act, and Assert comment for its intent. A green check run is not a substitute. Every pull request is reviewed against this file and the language files, by the maintainer and often by a second AI.

## This repository

> **Fill this in for each repository.** List the rules that apply here and nowhere else, each with its reason, and delete this note. Typical entries:
>
> - **Supported versions:** the oldest version of each language or runtime the project supports and CI tests, and that raising one is a breaking change.
> - **Ported or generated code:** which parts are ports of another implementation or generated from another source, so [Porting and conversion](#porting-and-conversion) applies, and how the correspondence is kept visible.
> - **Shared test data:** whether there are data-driven cases that stand in for individual tests, and how each case file documents what its cases have in common.
> - **Untrusted input:** what input may be hostile, and which limits protect against it, so that a realistic attack on them counts as a real-user case in review.
>
> If the repository has no rules of its own, replace this note with "None beyond the standard above."
