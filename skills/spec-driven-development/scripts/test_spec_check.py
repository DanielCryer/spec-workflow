import importlib.util
import subprocess
import sys
from pathlib import Path

MODULE_PATH = Path(__file__).with_name("spec_check.py")
_SPEC = importlib.util.spec_from_file_location("spec_check", MODULE_PATH)
assert _SPEC and _SPEC.loader
spec_check = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = spec_check
_SPEC.loader.exec_module(spec_check)


def levels(findings):
    return [finding.level for finding in findings]


def test_plan_items_join_continuation_lines():
    items = spec_check.parse_plan(
        "# plan\n\n- [x] first item\n      wrapped tail\n- [ ] second\n"
    )

    assert [(item.line, item.checked, item.text) for item in items] == [
        (3, True, "first item wrapped tail"),
        (5, False, "second"),
    ]


def test_symbol_candidates_skip_artifacts_endpoints_and_lowercase():
    text = (
        "`Core` `pytest` `snapshot.json` `/state` `list`/`active` "
        "`Event.to_record` `core.py`"
    )

    assert spec_check.symbol_candidates(text) == ["Core", "to_record"]


def test_symbol_candidates_read_cpp_names():
    text = (
        "`ChatRouter.hpp` `ntpro::dto::FieldMask` `FieldMask<T>` "
        "`ResetFieldsByFlag()` `std::string` `QuoteEngine.cpp`"
    )

    assert spec_check.symbol_candidates(text) == ["FieldMask", "ResetFieldsByFlag"]


def test_dotfiles_and_paths_are_not_symbols():
    text = "`.gitignore` `.github` `pyproject.toml` `Event.to_record` `a.b`"

    assert spec_check.symbol_candidates(text) == ["to_record", "b"]


def test_unknown_symbol_is_an_error_only_in_checked_items():
    plan = spec_check.parse_plan(
        "- [x] has `Core`\n- [x] has `Missing`\n- [ ] has `Future`\n"
    )

    findings = spec_check.check_plan_symbols(plan, "class Core: pass", "plan.md")

    assert [(finding.level, finding.where) for finding in findings] == [
        ("error", "plan.md:2")
    ]


def test_commit_refs_resolve_and_report_unknown(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    for command in (
        ["git", "init", "-q"],
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "--allow-empty", "-qm", "one"],
    ):
        subprocess.run(command, cwd=repo, check=True, capture_output=True)
    head = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()

    findings = spec_check.check_commit_refs(
        [("spec.md", f"repo@{head} bare @{head} repo@deadbeefcafe other@1234567")],
        {"repo": repo},
        "repo",
    )

    assert levels(findings) == ["error", "warn"]
    assert "deadbeefcafe" in findings[0].message


def test_file_refs_check_bounds_ambiguity_and_missing_files(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "a" / "mod.py").write_text("one\ntwo\nthree\n", encoding="utf-8")
    (tmp_path / "b" / "mod.py").write_text("one\n", encoding="utf-8")
    (tmp_path / "only.py").write_text("one\ntwo\n", encoding="utf-8")

    index = spec_check.index_files([tmp_path])
    findings = spec_check.check_file_refs(
        [("d.md", "only.py:2 ok, only.py:9 past, mod.py:1 ambiguous, nope.py:1 missing")],
        index,
    )

    messages = [finding.message for finding in findings]
    assert levels(findings) == ["warn", "warn", "warn"]
    assert "past the end" in messages[0]
    assert "several files match" in messages[1]
    assert "not found" in messages[2]


def test_numbering_reports_duplicates_index_drift_and_dangling_refs():
    decisions = (
        "## Действующие решения\n\n- **D1** — one\n\n"
        "## D1. one — 2026-11-03\n\n## D2. two — 2026-11-03\n\n"
        "## D2. two again — 2026-11-03\n"
    )
    problems = "## P1. one — 2026-11-03\n\n## P3. three — 2026-11-03\n"

    findings = spec_check.check_numbering(
        decisions, problems, [("plan.md", "see P2 and D9")]
    )

    messages = [finding.message for finding in findings]
    assert any("D2 is declared twice" in message for message in messages)
    assert any("D2 is missing from the active index" in message for message in messages)
    assert any("refers to P2" in message for message in messages)
    assert any("refers to D9" in message for message in messages)


def test_a_gap_in_the_sequence_is_not_a_finding():
    decisions = (
        "## Действующие решения\n\n- **D1** — one\n- **D4** — four\n\n"
        "## D1. one — 2026-11-03\n\n## D4. four — 2026-11-03\n"
    )
    problems = "## P1. one — 2026-11-03\n\n## P3. three — 2026-11-03\n"

    findings = spec_check.check_numbering(decisions, problems, [])

    assert findings == []


def test_thematic_summary_indexes_decisions_without_a_line_per_record():
    decisions = (
        "## Действующие решения\n\n"
        "- **Маски и поля** — роли выражаются тегами (D1, D2, D3).\n"
        "- **Совместимость** — новые поля только опциональные (D4).\n\n"
        "## D1. one — 2026-11-03\n\n## D2. two — 2026-11-03\n\n"
        "## D3. three — 2026-11-03\n\n## D4. four — 2026-11-03\n"
    )

    assert spec_check.check_numbering(decisions, "", []) == []

    decisions += "\n## D5. five — 2026-11-03\n"
    findings = spec_check.check_numbering(decisions, "", [])

    assert [finding.message for finding in findings] == [
        "D5 is missing from the active index"
    ]


def test_absorbed_records_need_no_summary_line():
    decisions = (
        "## Действующие решения\n\n- **Тема** — (D1)\n\n"
        "## D1. one — 2026-11-03\n\n"
        "## D2. two — влито в D1 — 2026-11-03\n\n- **Статус**: объединено с D1\n\n"
        "## D3. three — 2026-11-03\n"
    )

    findings = spec_check.check_numbering(decisions, "", [])

    assert spec_check.absorbed_decisions(decisions) == {2}
    assert [finding.message for finding in findings] == [
        "D3 is missing from the active index"
    ]


def test_index_mode_controls_how_strictly_the_summary_is_read():
    decisions = (
        "## Действующие решения\n\n- **Тема** — (D1, D2)\n\n"
        "## D1. one — 2026-11-03\n\n## D2. two — 2026-11-03\n"
    )

    strict = spec_check.check_numbering(decisions, "", [], index_mode="strict")
    assert sorted(finding.message for finding in strict) == [
        "D1 is missing from the active index",
        "D2 is missing from the active index",
    ]

    assert spec_check.check_numbering(decisions, "", [], index_mode="off") == []

    without_summary = "## D1. one — 2026-11-03\n"
    findings = spec_check.check_numbering(without_summary, "", [], index_mode="summary")

    assert levels(findings) == ["warn"]
    assert "no active decisions summary" in findings[0].message


def test_shortcut_needs_a_return_condition():
    assert spec_check.shortcut_complete(
        "shortcut: rescans the journal; switch to an offset when the file grows past 10k"
    )
    assert spec_check.shortcut_complete(
        "shortcut: only plain http is tunnelled. Revisit with P5."
    )
    assert not spec_check.shortcut_complete(
        "shortcut: capped pagination; above 1000 sessions the list is incomplete"
    )
    assert not spec_check.shortcut_complete("shortcut: keeps everything in memory for now")


def test_todo_cap_counts_only_checkboxes():
    text = "\n".join(f"- [ ] action {index}" for index in range(16))

    assert levels(spec_check.check_todo(text, limit=15)) == ["warn"]
    assert spec_check.check_todo(text, limit=16) == []


def test_context_derives_repos_and_roots_from_index(tmp_path):
    spec = tmp_path / "spec"
    repo = tmp_path / "r"
    (spec / "sub").mkdir(parents=True)
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "pkg.py").write_text("class Core:\n    pass\n", encoding="utf-8")
    (spec / "sub" / "README.md").write_text(
        "---\nrepos: [r]\nref_roots: [proto]\n---\n",
        encoding="utf-8",
    )

    context = spec_check.load_context(spec / "sub", tmp_path)

    assert context.repos == {"r": (tmp_path / "r").resolve()}
    assert context.primary == "r"
    assert (repo / "src").resolve() in context.code_roots
    assert (tmp_path / "proto").resolve() in context.file_roots


def test_context_resolves_repo_paths_and_submodules(tmp_path):
    spec = tmp_path / "spec"
    (spec).mkdir()
    (tmp_path / "beta" / "Sources" / "UiFramework" / "src").mkdir(parents=True)
    (spec / "README.md").write_text(
        "---\nrepos: [beta, beta/Sources/UiFramework, Alias=beta/Sources/UiFramework]\n---\n",
        encoding="utf-8",
    )

    context = spec_check.load_context(spec, tmp_path)

    assert context.repos == {
        "beta": (tmp_path / "beta").resolve(),
        "UiFramework": (tmp_path / "beta" / "Sources" / "UiFramework").resolve(),
        "Alias": (tmp_path / "beta" / "Sources" / "UiFramework").resolve(),
    }
    assert context.primary == "beta"


def _spec_dir(tmp_path: Path) -> Path:
    spec = tmp_path / "spec"
    spec.mkdir(exist_ok=True)
    (spec / "README.md").write_text(
        "---\nrepos: [beta, beta/Sources/UiFramework]\n---\n", encoding="utf-8"
    )
    return spec


def test_commit_refs_resolve_in_a_submodule(tmp_path):
    module = tmp_path / "beta" / "Sources" / "UiFramework"
    module.mkdir(parents=True)
    for command in (
        ["git", "init", "-q"],
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "--allow-empty", "-qm", "one"],
    ):
        subprocess.run(command, cwd=module, check=True, capture_output=True)
    head = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=module,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()

    context = spec_check.load_context(_spec_dir(tmp_path), tmp_path)
    findings = spec_check.check_commit_refs(
        [("README.md", f"UiFramework@{head}")], context.repos, context.primary
    )

    assert findings == []


def test_end_to_end_fixture(tmp_path):
    spec = tmp_path / "spec"
    src = tmp_path / "r" / "src"
    spec.mkdir()
    src.mkdir(parents=True)
    (src / "pkg.py").write_text("class Core:\n    pass\n", encoding="utf-8")
    (spec / "README.md").write_text("---\nrepos: [r]\n---\n", encoding="utf-8")
    (spec / "plan.md").write_text(
        "- [x] `Core` is there, tests/test_core.py\n", encoding="utf-8"
    )
    (spec / "decisions.md").write_text(
        "## Действующие решения\n\n- **D1** — one\n\n## D1. one — 2026-11-03\n",
        encoding="utf-8",
    )
    (spec / "problems.md").write_text("", encoding="utf-8")
    (spec / "todo.md").write_text("- [ ] one\n", encoding="utf-8")

    context = spec_check.load_context(spec, tmp_path)
    assert spec_check.run_checks(context) == []

    (spec / "plan.md").write_text(
        "- [x] `Missing` is there, tests/test_core.py\n", encoding="utf-8"
    )
    findings = spec_check.run_checks(context)

    assert [(finding.check, finding.level) for finding in findings] == [
        ("symbols", "error")
    ]


def _cpp_spec(tmp_path: Path, plan: str, code_roots: str = "") -> Path:
    """A spec over a C++ repository: Sources/ and Externals/, as in real projects."""
    spec = tmp_path / "spec"
    sources = tmp_path / "beta" / "Sources"
    spec.mkdir()
    sources.mkdir(parents=True)
    (sources / "quote_engine.cpp").write_text(
        "class QuoteEngine\n{\npublic:\n    void ResetFieldsByFlag();\n};\n",
        encoding="utf-8",
    )
    (sources / "QuoteEngine.hpp").write_text(
        "class QuoteEngine\n{\n    void ResetFieldsByFlag();\n};\n", encoding="utf-8"
    )
    front = "---\nrepos: [beta]\n" + (f"code_roots: [{code_roots}]\n" if code_roots else "")
    (spec / "README.md").write_text(front + "---\n", encoding="utf-8")
    (spec / "plan.md").write_text(plan, encoding="utf-8")
    return spec


def test_cpp_names_resolve_against_cpp_files(tmp_path):
    spec = _cpp_spec(
        tmp_path,
        "- [x] `QuoteEngine` and `ntpro::dto::QuoteEngine` and `ResetFieldsByFlag()` "
        "in `Sources/quote_engine.cpp`, tests/test_engine.cpp\n",
    )

    context = spec_check.load_context(spec, tmp_path)

    assert spec_check.run_checks(context) == []


def test_stale_cpp_name_is_an_error(tmp_path):
    spec = _cpp_spec(
        tmp_path,
        "- [x] `QuoteEnginee` in `Sources/quote_engine.cpp`, tests/test_engine.cpp\n",
    )

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert [(finding.check, finding.level, finding.where) for finding in findings] == [
        ("symbols", "error", "plan.md:1")
    ]
    assert "QuoteEnginee" in findings[0].message


def test_vendor_and_build_trees_are_not_code(tmp_path):
    spec = _cpp_spec(
        tmp_path,
        "- [x] `VendorOnly` in `Sources/quote_engine.cpp`, tests/test_engine.cpp\n",
    )
    for directory in ("Externals", "build"):
        path = tmp_path / "beta" / directory
        path.mkdir()
        (path / "third_party.cpp").write_text("class VendorOnly {};\n", encoding="utf-8")

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert [(finding.check, finding.level) for finding in findings] == [
        ("symbols", "error")
    ]


def test_code_roots_narrow_the_code_that_is_read(tmp_path):
    spec = _cpp_spec(
        tmp_path,
        "- [x] `Elsewhere` in `Sources/quote_engine.cpp`, tests/test_engine.cpp\n",
        code_roots="beta/Sources",
    )
    elsewhere = tmp_path / "beta" / "SystemTests"
    elsewhere.mkdir()
    (elsewhere / "helper.cpp").write_text("class Elsewhere {};\n", encoding="utf-8")

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert [(finding.check, finding.level) for finding in findings] == [
        ("symbols", "error")
    ]


def test_stage_checkboxes_are_checked_like_plan_items(tmp_path):
    spec = _cpp_spec(tmp_path, "# План\n\n- [ ] Позже.\n")
    stages = spec / "stages"
    stages.mkdir()
    (stages / "01-prototype.md").write_text(
        "# Этап 1\n\n- [x] `QuoteEngine` in `Sources/quote_engine.cpp`\n"
        "- [x] `Ghost` in `Sources/quote_engine.cpp`\n"
        "- [x] Вопрос решён без ссылок\n",
        encoding="utf-8",
    )

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert [(finding.check, finding.level, finding.where) for finding in findings] == [
        ("symbols", "error", "stages/01-prototype.md:4")
    ]


def test_checked_item_needs_no_commit_or_test(tmp_path):
    spec = _cpp_spec(tmp_path, "- [x] `QuoteEngine` готов\n")

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert findings == []


def test_cpp_file_refs_check_bounds(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "quote_engine.cpp").write_text("one\ntwo\n", encoding="utf-8")

    documents = [
        (
            "plan.md",
            "`src/quote_engine.cpp:2` ok, `src/quote_engine.cpp:99` past the end",
        )
    ]

    index = spec_check.index_files([tmp_path / "src"])
    findings = spec_check.check_file_refs(documents, index)

    assert [(finding.check, finding.level) for finding in findings] == [("paths", "warn")]
    assert "past the end" in findings[0].message


def test_shortcut_is_a_comment_marker_only(tmp_path):
    source = tmp_path / "legacy.cpp"
    source.write_text(
        "// shortcut: only plain http is tunnelled. Revisit with P5.\n"
        "# shortcut: keeps everything in memory\n"
        "/* shortcut: capped pagination; switch to an offset above 1000 */\n"
        'const char* msg = "shortcut: inside a string";\n'
        '"""shortcut: inside a docstring"""\n'
        "connectUnique(true, mAddDealShortcut, &QShortcut::activated, this);\n",
        encoding="utf-8",
    )

    findings = spec_check.check_shortcuts([source], lambda path: path.name)

    assert [(finding.where, finding.message) for finding in findings] == [
        ("legacy.cpp:2", "shortcut states no limit or no return condition")
    ]


def test_shortcut_paragraph_is_read_to_its_end(tmp_path):
    source = tmp_path / "long.cpp"
    source.write_text(
        "// shortcut: capped pagination;\n"
        "// keeps the list in memory;\n"
        "// fine for now;\n"
        "// revisit when sessions grow past 10k\n",
        encoding="utf-8",
    )

    assert spec_check.check_shortcuts([source], lambda path: path.name) == []


def test_shortcut_does_not_borrow_a_condition_from_code(tmp_path):
    source = tmp_path / "code.cpp"
    source.write_text(
        "// shortcut: only plain http\n"
        "int b = 1; if (b) { b = 2; }\n",
        encoding="utf-8",
    )

    findings = spec_check.check_shortcuts([source], lambda path: path.name)

    assert [(finding.where, finding.message) for finding in findings] == [
        ("code.cpp:1", "shortcut states no limit or no return condition")
    ]


def test_cpp_shortcut_markers_are_read(tmp_path):
    spec = _cpp_spec(tmp_path, "")
    source = tmp_path / "beta" / "Sources" / "legacy.cpp"
    source.write_text(
        "// shortcut: only plain http is tunnelled. Revisit with P5.\n"
        "// shortcut: keeps everything in memory\n",
        encoding="utf-8",
    )

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert [finding.message for finding in findings] == [
        "shortcut states no limit or no return condition"
    ]
    assert findings[0].where.endswith("legacy.cpp:2")


def test_problem_journal_reads_the_archive(tmp_path):
    (tmp_path / "archive").mkdir()
    (tmp_path / "problems.md").write_text("## P2. live — 2026-11-03\n", encoding="utf-8")
    (tmp_path / "archive" / "problems.md").write_text(
        "## P1. closed — 2026-11-03\n", encoding="utf-8"
    )

    journals, findings = spec_check.collect_journals(tmp_path)
    findings += spec_check.check_journal_numbering(journals)
    findings += spec_check.check_references([("plan.md", "see P1 and P2")], journals)

    assert findings == []


def test_merged_record_marker_is_not_a_reference(tmp_path):
    (tmp_path / "decisions.md").write_text(
        "# Решения\n\n"
        "## Действующие решения\n\n"
        "- **Тема** — правило (D3).\n\n"
        "## D3. Объединённая запись + D1, D2 — 2026-11-03\n\n"
        "- **Статус:** действует\n\n"
        "## Снято\n\n"
        "- D1 → влито в D3\n"
        "- D2 → влито в D3\n",
        encoding="utf-8",
    )

    journals, findings = spec_check.collect_journals(tmp_path)
    findings += spec_check.check_references(
        [("decisions.md", (tmp_path / "decisions.md").read_text(encoding="utf-8"))],
        journals,
    )

    assert [finding.message for finding in findings if "D1" in finding.message or "D2" in finding.message] == []


def _stage_spec(
    tmp_path,
    *,
    code="tc",
    journal=None,
    summary=None,
    problems=None,
    card=True,
    stage="10-ownership",
    root_decisions=None,
):
    spec = tmp_path / "spec"
    spec.mkdir()
    (spec / "README.md").write_text("---\ntask: T-1\nrepos: []\n---\n", encoding="utf-8")
    folder = spec / "stages" / stage
    folder.mkdir(parents=True)
    if card:
        (folder / "stage.md").write_text(f"# Этап\n\n**Код:** {code}\n", encoding="utf-8")
    if journal is not None:
        text = journal
        if summary is not None:
            text = f"## Действующие решения\n\n{summary}\n\n{text}"
        (folder / "decisions.md").write_text(text, encoding="utf-8")
    if problems is not None:
        (folder / "problems.md").write_text(problems, encoding="utf-8")
    if root_decisions is not None:
        (spec / "decisions.md").write_text(root_decisions, encoding="utf-8")
    return spec


def test_stage_journal_numbers_carry_the_stage_code(tmp_path):
    spec = _stage_spec(
        tmp_path,
        journal="## Dtc.1. Один писатель\n",
        summary="- **Dtc.1** — один писатель",
    )

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert findings == []


def test_stage_journal_record_without_a_code_is_an_error(tmp_path):
    spec = _stage_spec(tmp_path, journal="## D2. Один писатель\n")

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert any("must be written Dtc.2" in finding.message for finding in findings)


def test_stage_journal_needs_a_code_on_the_card(tmp_path):
    spec = _stage_spec(tmp_path, card=False, journal="## Dtc.1. Один писатель\n")

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert any("no stage.md with a code" in finding.message for finding in findings)


def test_stage_code_must_be_unique_and_lowercase(tmp_path):
    spec = _stage_spec(tmp_path, journal="## Dtc.1. Один писатель\n")
    other = spec / "stages" / "11-requests"
    other.mkdir()
    (other / "stage.md").write_text("**Код:** tc\n", encoding="utf-8")
    (other / "decisions.md").write_text("## Dtc.1. Запрос\n", encoding="utf-8")

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert any("declared twice" in finding.message for finding in findings)
    assert any("already used by another stage" in finding.message for finding in findings)


def test_stage_journal_without_a_summary_is_a_warning(tmp_path):
    spec = _stage_spec(tmp_path, journal="## Dtc.1. Один писатель\n")

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert [(finding.level, finding.message) for finding in findings] == [
        ("warn", "no active decisions summary, the index is not checked")
    ]


def test_stage_summary_must_name_every_stage_record(tmp_path):
    spec = _stage_spec(
        tmp_path,
        journal="## Dtc.1. Один писатель\n\n## Dtc.2. Второй\n",
        summary="- **Dtc.1** — один писатель",
    )

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert [finding.message for finding in findings] == [
        "Dtc.2 is missing from the active index"
    ]


def test_stage_summary_listing_an_unknown_number_is_an_error(tmp_path):
    spec = _stage_spec(
        tmp_path,
        journal="## Dtc.1. Один писатель\n",
        summary="- **Dtc.1** — один писатель\n- **Dtc.9** — записи нет",
    )

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert any(
        finding.message == "index lists Dtc.9, which has no record"
        for finding in findings
    )


def test_stage_summary_counts_only_its_own_code(tmp_path):
    spec = _stage_spec(
        tmp_path,
        journal="## Dtc.1. Один писатель\n",
        summary="- **D1** — корневая запись, не этап",
        root_decisions=(
            "## Действующие решения\n\n- **D1** — корневое\n\n## D1. Корневое\n"
        ),
    )

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert [finding.message for finding in findings] == [
        "Dtc.1 is missing from the active index"
    ]


def test_stage_summary_may_be_a_thematic_digest(tmp_path):
    spec = _stage_spec(
        tmp_path,
        journal="## Dtc.1. Один писатель\n\n## Dtc.2. Второй\n",
        summary="- **Писатели** — один и второй (Dtc.1, Dtc.2)",
    )

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert findings == []


def test_index_off_skips_the_stage_summary(tmp_path):
    spec = _stage_spec(tmp_path, journal="## Dtc.1. Один писатель\n")

    findings = spec_check.run_checks(
        spec_check.load_context(spec, tmp_path), index_mode="off"
    )

    assert findings == []


def test_coded_reference_resolves_and_unknown_one_is_reported(tmp_path):
    spec = _stage_spec(
        tmp_path,
        journal="## Dtc.1. Один писатель\n",
        summary="- **Dtc.1** — один писатель",
        root_decisions=(
            "## Действующие решения\n\n- **D1** — ссылка на Dtc.1\n- **D2** — ссылка на Dtc.9\n\n"
            "## D1. Ссылка на Dtc.1\n\n## D2. Ссылка на Dtc.9\n"
        ),
    )

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert [finding.message for finding in findings] == [
        "refers to Dtc.9, which is not declared"
    ]


def test_moved_record_is_named_on_both_sides(tmp_path):
    spec = _stage_spec(
        tmp_path,
        journal="## Dtc.1. Один писатель\n\n- **Было:** D5\n",
        summary="- **Dtc.1** — один писатель",
        root_decisions=(
            "## Действующие решения\n\n- **D1** — корневое\n\n"
            "## D1. Корневое\n\n"
            "## Перенесено\n\n"
            "- D5 → Dtc.1 — stages/10-ownership/decisions.md\n"
        ),
    )

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert findings == []


def test_transfer_without_the_old_number_on_the_record_is_an_error(tmp_path):
    spec = _stage_spec(
        tmp_path,
        journal="## Dtc.1. Один писатель\n",
        root_decisions=(
            "## Действующие решения\n\n- **D1** — корневое\n\n"
            "## D1. Корневое\n\n"
            "## Перенесено\n\n"
            "- D5 → Dtc.1 — stages/10-ownership/decisions.md\n"
        ),
    )

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert any("no '**Было:** D5'" in finding.message for finding in findings)


def test_record_without_a_transfer_line_is_an_error(tmp_path):
    spec = _stage_spec(tmp_path, journal="## Dtc.1. Один писатель\n\n- **Было:** D5\n")

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert any("no transfer line" in finding.message for finding in findings)


def test_rule_sources_are_not_paired_with_a_decision(tmp_path):
    spec = _stage_spec(
        tmp_path,
        journal="## Dtc.1. Маски\n",
        summary="- **Dtc.1** — маски",
        problems="## Ptc.1. Проблема\n",
    )
    rules = spec / "rules"
    rules.mkdir()
    (rules / "masks.md").write_text(
        "# Маски\n\n## Источники\n\n- Dtc.1\n- Ptc.1\n", encoding="utf-8"
    )

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert findings == []


def test_retired_line_keeps_a_merged_number_occupied(tmp_path):
    spec = _stage_spec(
        tmp_path,
        summary="- **Dtc.1** — один писатель",
        journal=(
            "## Dtc.1. Один писатель\n\n"
            "## Снято\n\n"
            "- Dtc.2 → влито в Dtc.1\n"
        ),
    )

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert findings == []


def test_retired_removal_needs_no_transfer_pair(tmp_path):
    spec = _stage_spec(
        tmp_path,
        summary="- **Dtc.1** — один писатель",
        journal=(
            "## Dtc.1. Один писатель\n\n"
            "## Снято\n\n"
            "- Dtc.2 → снято: не решение\n"
        ),
    )

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert findings == []


def test_reference_to_a_retired_number_is_a_warning(tmp_path):
    spec = _stage_spec(
        tmp_path,
        summary="- **Dtc.1** — один писатель",
        journal=(
            "## Dtc.1. Один писатель\n\n"
            "## Снято\n\n"
            "- Dtc.2 → влито в Dtc.1\n"
        ),
    )
    (spec / "spec.md").write_text("# Требования\n\n- См. Dtc.2.\n", encoding="utf-8")

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert [(finding.level, finding.check) for finding in findings] == [("warn", "numbering")]
    assert "Dtc.2" in findings[0].message and "rewrite" in findings[0].message


def test_record_promoted_to_the_root_is_named_on_both_sides(tmp_path):
    spec = _stage_spec(
        tmp_path,
        summary="- **Dtc.1** — осталось на месте",
        journal=(
            "## Dtc.1. Осталось на месте\n\n"
            "## Перенесено\n\n"
            "- Dtc.2 → D3\n"
        ),
        root_decisions=(
            "## Действующие решения\n\n"
            "- **D1** — первое\n- **D2** — второе\n- **D3** — уехало из этапа\n\n"
            "## D1. Первое\n\n## D2. Второе\n\n## D3. Уехало из этапа\n\n- **Было:** Dtc.2\n"
        ),
    )

    findings = spec_check.run_checks(spec_check.load_context(spec, tmp_path))

    assert findings == []


def test_requirement_without_a_scenario_is_a_warning():
    text = (
        "## Требования\n\n"
        "### Требование: Сумма\n\n"
        "Поле суммы.\n\n"
        "### Требование: Комиссия\n\n"
        "#### Сценарий: Нулевая комиссия\n\n"
        "- **Когда** комиссия 0\n- **То** сумма не проверяется\n"
    )

    findings = spec_check.check_spec_scenarios(text)

    assert [finding.message for finding in findings] == [
        "line 3: requirement «Сумма» has no scenario"
    ]


def test_scenario_counts_only_for_the_requirement_above_it():
    text = (
        "#### Сценарий: Сирота\n\n"
        "## Требование: Одно\n\n"
        "#### Сценарий: Первый\n\n"
        "#### Сценарий: Второй\n\n"
        "```\n## Требование: В коде\n```\n"
    )

    assert spec_check.parse_requirements(text) == [("Одно", 3, 2)]



def test_frontmatter_keeps_a_hash_inside_a_value():
    front = spec_check.parse_frontmatter(
        "---\ntitle: Фикс issue#12\npr: https://x/pull/1#discussion\n"
        "repos: [core, api]  # комментарий\n---\n"
    )

    assert front["title"] == "Фикс issue#12"
    assert front["pr"] == "https://x/pull/1#discussion"
    assert front["repos"] == ["core", "api"]


def test_unknown_status_is_an_error_and_решено_needs_a_link():
    decisions = spec_check.Journal(
        "D", "", "decisions.md",
        "## D1. one — 2026-11-03\n\n- **Статус:** отменено\n\n"
        "## D2. two — 2026-11-03\n\n- **Статус:** действует\n",
    )
    problems = spec_check.Journal(
        "P", "", "problems.md",
        "## P1. one — 2026-11-03\n\n- **Статус:** решено\n- **Ссылки:** —\n\n"
        "## P2. two — 2026-11-03\n\n- **Статус:** решено\n",
    )

    findings = spec_check.check_statuses([decisions, problems], Path("/nonexistent"))

    assert [(f.level, f.where, f.message) for f in findings] == [
        ("error", "decisions.md", "D1: `отменено` is not one of ['действует', 'заменено', 'объединено', 'снято']"),
        ("error", "problems.md", "P2 is решено without a link in **Ссылки:**"),
    ]


def test_open_problem_status_is_accepted():
    problems = spec_check.Journal(
        "P", "", "problems.md", "## P1. one — 2026-11-03\n\n- **Статус:** открыто\n"
    )

    assert spec_check.check_statuses([problems], Path("/nonexistent")) == []
