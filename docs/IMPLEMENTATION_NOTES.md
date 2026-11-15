# pdynamo3-eh: implementation notes

This fork exists so EasyHybrid can bundle its own copy of pDynamo3 (as a git
submodule, the same way `graphics_engine`/vismol already is) instead of
depending on a separately installed, separately patched pDynamo3 that every
user had to set up and keep in sync by hand.

It is a fork of [pdynamo/pDynamo3](https://github.com/pdynamo/pDynamo3)
(based on commit `6b28dd8`, "MOL2 Corrections"). Everything in this document
was reconciled on **2026-11-15** from two places that had diverged:

1. EasyHybrid's `~/programs/pDynamo3` working install — local, **uncommitted**
   modifications (never pushed anywhere, confirmed with the project's author
   before starting this work).
2. EasyHybrid's own `src/util/extras/` — a second, independently patched copy
   of some of the same files, with different fixes.

Neither copy was simply "newer" than the other; several files needed a real
file-by-file reconciliation, described below.

## What was reconciled

### Added (new files, untracked additions to the plain pDynamo3 install)

- `pBabel/ARCFileReader.py`
- `pBabel/MOL2AtomTypesToDYFF.py` — Tripos MOL2 atom type → DYFF type map,
  used by `MMModel.BuildModel`'s `ff_type='DYFF'` patch (see below).
- `pMolecule/QCModel/QCModelXTB.py`

### Modified (applied as-is from the uncommitted local diff)

- `pBabel/AmberTopologyFileReader.py`
- `pBabel/__init__.py`
- `pMolecule/QCModel/QCModelORCA.py`
- `pMolecule/QCModel/__init__.py`
- `pMolecule/MMModel/MMModel.py` — the 2024-09-11 Tripos/MOL2 atom-type
  correction patch (`BuildModel`'s `ff_type` argument).
- `parameters/forceFields/dyff/dyff-1.0/{atomTypes,patterns}.yaml` — the Mg
  (non-metal-site) entries.

### `pBabel/MOL2FileReader.py` — reconciled by hand, not a straight patch

The uncommitted local diff was based on the MOL2 reader **before** upstream's
own "MOL2 Corrections" rewrite (substructure-section-based `Sequence`
construction), so it no longer applied as a patch. Reconciled on top of the
newer upstream base:

- `system.atomType_FromMol2` (the raw per-atom SYBYL/AMBER/CHARMM type
  strings) is captured again — read by `MMModel.BuildModel`'s patch above and
  by EasyHybrid's guanidinium-typing correction.
- Duplicate-atom-name ("altLoc") disambiguation for `Sequence.FromAtomPaths`,
  re-added against the new substructure-based path builder
  (`PreprocessSubstructures`).
- `GuessSymbol()`: EasyHybrid's own element-guessing heuristic for ambiguous
  short AMBER/CHARMM/Gabedit atom types, carried forward with its real bug
  fixed (see below) and wired into `AtomicNumberFromAtomType`'s own fallback
  too.

**Not carried forward:** `src/util/extras/MOL2FileReader.py` (the second,
464-line copy) — confirmed dead code before starting: EasyHybrid's own
`src/util/extras/__init__.py` is broken (imports modules that do not exist in
that folder), so `import util.extras` always fails, and two GUI files already
documented working around it for exactly this reason.

## Real bugs found and fixed during reconciliation

These are not stylistic cleanups — each one silently produced a wrong result
before the fix, confirmed against real input files, not just by code review.

1. **`AtomicNumberFromAtomType`'s fallback misread elements.** For an atom
   type not in the `_AtomTypes` table, it tried `PeriodicTable.AtomicNumber`
   on the bare type string. AMBER/CHARMM/Gabedit-style types routinely collide
   with two-letter element symbols: type `"OS"` (an ether/ester oxygen) was
   read as **Osmium**; `"NA"` (an amine nitrogen) as Sodium; `"CA"` (an
   alpha carbon) as Calcium. Confirmed on a real ligand file,
   `examples/mol2/valacyclovir.mol2` (a Gabedit export) from the EasyHybrid3
   repository, where the first fix attempt only patched the *name*-guessing
   heuristic (`GuessSymbol`, see point 3) and still produced Osmium, because
   this fallback — inside `AtomicNumberFromAtomType` itself — ran first and
   never reached it. Fixed by routing this fallback through `GuessSymbol`
   too, using the atom's own name to disambiguate.

2. **`PreprocessSubstructures` could leave a broken partial result.** When a
   MOL2 file's `ATOM` and `SUBSTRUCTURE` sections disagree on a residue's
   `subst_name` (observed on the same Gabedit file above: `ATOM` said
   `"VALACYCLOVIR"`, `SUBSTRUCTURE` said `"RES1"` for the same `subst_id`),
   the function already detected the mismatch and warned, but left
   `self.atomPaths` **partially filled** instead of leaving it unset. Since
   `ToSystem()` checks `hasattr(self, "atomPaths")` to decide whether to use
   `Sequence.FromAtomPaths` or fall back to the simpler `Sequence.FromAtoms`,
   the partial list was used anyway and `Sequence.FromAtomPaths` raised
   `ValueError: The "atomPaths" and "atoms" arguments are incompatible.`
   instead of the graceful fallback the code already intended. Fixed by
   deleting the partial `atomPaths` when the mismatch is found.

3. **`GuessSymbol` (the element-name heuristic carried over from
   EasyHybrid's local copy) had its boolean checks silently disabled.**
   Several conditions were written as `if atom_name[0].isalpha:` /
   `if atom_name[1].isupper:` — missing the `()` call, so each one evaluated
   a *bound method object* (always truthy) instead of actually testing the
   character. In practice this meant the function always took its most
   complex branch regardless of the real shape of the atom name. Fixed by
   adding the missing calls; the logic now matches what its own comments
   already described.

4. **Two latent `NameError`s, never triggered in practice but real bugs:**
   - `MOL2FileReader.ToSystem()`'s exception handler caught `except Error`,
     an undefined name — any real failure inside the `try` block would have
     raised `NameError` instead of the intended `TextFileReaderError`. Now
     catches `Exception`.
   - `MOL2FileReader.PathToAtomNames` / `PathToCharges` / `PathToCoordinates3`
     (upstream's own code) called `selfClass.FromPath(path)` without `path`
     ever being a parameter of the method — calling any of them would have
     raised `NameError`. Fixed by adding the missing parameter (matching
     `PathToSystem`, which already had it correctly).

5. **Unrelated to any of the above, found incidentally while compiling the
   whole tree:** `pMolecule/QCModel/QCDispersionModelDFTD2.py` has been
   syntactically broken since this repository's very first commit (a
   malformed docstring, two unclosed parentheses) — it has never been
   importable in any pDynamo3 install, under any patch set. Only the syntax
   was fixed (see commit `e3fee47`); the class also references
   `EnergyModelState` without importing it and `BuildModel` never returns
   the state it builds, neither of which was touched, since this module is
   apparently never exercised anywhere and fixing those would need testing
   against real DFT-D2 behaviour rather than a guess. Worth reporting
   upstream.

## Verification

- Whole tree compiles: `python3 -m compileall .` (clean).
- `pBabel.MOL2FileReader` tested by hand against two real files from the
  EasyHybrid3 repository: `examples/mol2/valacyclovir.mol2` (Gabedit,
  AMBER-style types, triggers bugs 1 and 2 above) and
  `examples/mol2/Fe_EDTA.mol2` (a genuine Fe complex, no `SUBSTRUCTURE`
  section at all) — correct elements and the `Sequence.FromAtoms` fallback
  in both cases.
- EasyHybrid3's full test suite (252 tests) passes with this fork as its
  only pDynamo3 (`src/pdynamo3-eh` submodule, `paths.py` pointed here,
  `easyhybrid.py`'s `PYTHONPATH`/`sys.path` entry now `insert(0, ...)`
  instead of `append(...)` so a stray `PYTHONPATH` from the user's shell
  profile cannot shadow it).

## Versioning

Tagged `v1.0.0-eh` at the point this document was written. Future changes to
this fork should get a new tag; EasyHybrid's own `.gitmodules` pins the exact
commit it was tested against.
