"""Command line: `doctor` checks the environment, `round` prints a round, `content check` and `content list` read the
content packs, `learners list` and `learners rebuild` read the learner records, `player import` logs what the Flashtap player recorded, `player journey` makes a learner's next journey for it, `player sync` pulls its answers in and pushes journeys, clips and learners out, `player clear-password` lets a name be claimed again and `player rehearse` plays journeys with simulated learners, `engine simulate` runs the adaptive
engine on simulated learners, `taxonomy missing` lists the key concepts with no picture, `voice lines`, `voice status` and `voice build` list and make the recorded voice, `talk write`, `talk list` and
`talk strike` write, show and strike the varied lines around a round, `openapi` writes the API's schema (the
source of the web app's types), `set` shows or changes a setting, `serve` starts the web server."""

import argparse
import io
import os
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from strata_python import cli as shared

from flashtap import __version__, content, rounds, settings
from flashtap.content import bundle
from flashtap.english import plural_of
from flashtap.learners.report import SkillInfo
from flashtap.server.app import PORT

if TYPE_CHECKING:
    from fastapi import FastAPI
    from strata_python.stories.store import StoryStore

    from flashtap.learners import store


def _create_app() -> "FastAPI":
    from flashtap.server.app import create_app  # here, so the other commands do not build the app

    return create_app()


def run_server(host: str, port: int) -> None:
    from flashtap.server import app as server_app

    server_app.main(["--host", host, "--port", str(port)])


def cmd_round(args: argparse.Namespace) -> int:
    _utf8()
    r = rounds.generate(
        rounds.Mode(args.mode) if args.mode else settings.mode(),
        args.choices or settings.choices(),
        args.seed,
        args.version,
    )
    if args.json:
        print(r.model_dump_json(indent=1))
        return 0
    print(f"{r.prompt}  {r.show}   ({r.mode} v{r.version}, {r.mechanic}, seed {r.seed})")
    if r.say != r.prompt:
        print(f"  said: {r.say}")
    for o in r.options:
        print(f"  {'*' if o.correct else ' '} {o.picture}  {o.word}" + (f"  ({o.distractor})" if o.distractor else ""))
    if r.pieces:
        print("  pieces: " + " ".join(p.picture for p in r.pieces))
    words = {p.id: p.picture for p in r.pieces}
    for s in r.places:
        wanted = "".join(words[k] for k in s.takes)
        print(
            f"  {s.picture or s.word}: {s.holds} of {wanted}"
            if s.holds < len(s.takes)
            else f"  {s.picture or s.word}: {wanted}"
        )
    return 0


def _utf8() -> None:
    # Pictures and IPA: a Windows console's default code page (cp1252) cannot print them, so write UTF-8.
    out = sys.stdout
    if isinstance(out, io.TextIOWrapper):
        cast("io.TextIOWrapper[Any]", out).reconfigure(encoding="utf-8")


def cmd_content_check(args: argparse.Namespace) -> int:
    """Exit 1 and name every problem when the packs break a rule (CI runs this; the server refuses to start too)."""
    _utf8()
    b = None
    if not args.packs:
        try:
            b = bundle.load()
        except (bundle.BundleError, OSError) as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
    r, problems = content.build(
        Path(args.packs) if args.packs else content.PACKS,
        (lambda reg: bundle.imported_edges(reg, b)) if b else None,
        (lambda reg: bundle.imported_objectives(reg, b)) if b else None,
    )
    for p in problems:
        print(p)
    if problems:
        print(f"{len(problems)} problem(s) in {len(r.packs)} pack(s)")
        return 1
    drifted = bundle.Drift([], [])
    if b:
        drifted = bundle.drift(r, b)
        for p in drifted.problems:
            print(p)
        if drifted.problems:
            print(
                f"{len(drifted.problems)} difference(s) between the packs and the curriculum bundle ({b.meta.content_hash})"
            )
            return 1
    from flashtap import snapshots

    word_count = len(r.words) or len(snapshots.load_picture_words())
    print(
        f"ok: {len(r.packs)} packs, {len(r.skills)} skills, {len(r.edges)} edges, {len(r.misconceptions)} misconceptions, "
        f"{len(r.gpcs())} GPCs, {word_count} words; {len(r.objectives)} objectives from the bundle"
    )
    for p in drifted.notes:
        print(f"note: {p}")
    return 0


def cmd_content_sync(args: argparse.Namespace) -> int:
    """Keep the part Flashtap plays of a learning-research export and write it over the committed bundle."""
    _utf8()
    try:
        b = bundle.sync(Path(args.source), Path(args.to) if args.to else bundle.BUNDLE)
    except (bundle.BundleError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(
        f"synced curriculum bundle {b.meta.schema_version} ({b.meta.content_hash}, from {b.meta.source_commit or 'unknown'}): "
        f"{len(b.bands)} bands, {len(b.skills)} skills, {len(b.edges)} edges, {len(b.objectives)} objectives"
    )
    return 0


def cmd_content_list(args: argparse.Namespace) -> int:
    _utf8()
    s = content.summarise(content.load(), {m.value: ids for m, ids in rounds.MODE_SKILLS.items()})
    if args.json:
        print(s.model_dump_json(indent=1))
        return 0
    strand = ""
    for k in sorted(s.skills, key=lambda k: (k.domain, k.strand)):
        if k.strand != strand:
            strand = k.strand
            print(f"{k.domain} / {strand}")
        tags = ", ".join([*k.stages, *(f"played in {m}" for m in k.modes)])
        print(f"  {k.id}  {k.title}" + (f"  ({tags})" if tags else ""))
    return 0


def cmd_content_coverage(args: argparse.Namespace) -> int:
    """How many skills of the research graph have a round (`content/coverage.py`)."""
    from flashtap.content import coverage
    from flashtap.learners import db

    _utf8()
    found = coverage.rows(coverage.best_rounds(db.open_engine()), args.subject or (), args.band or ())
    if args.json:
        print(coverage.as_json(found))
        return 0
    print("\n".join(coverage.lines(found)))
    if args.missing:
        print("\n".join(["", "No round yet:", *(f"  {r.band} {s}" for r in found for s in r.missing)]))
    return 0


def cmd_content_adopted(args: argparse.Namespace) -> int:
    """The skills to take out of draft in learning-research: research ids only, one a line, for its `adopt.py`."""
    from sqlalchemy.orm import Session

    from flashtap.content import coverage
    from flashtap.learners import db

    _utf8()
    with Session(db.open_engine()) as s:
        for skill in coverage.adopted(s):
            print(skill)
    return 0


def _skills() -> list[SkillInfo]:
    s = content.summarise(content.load(), {m.value: ids for m, ids in rounds.MODE_SKILLS.items()})
    return [SkillInfo(id=k.id, title=k.title, domain=k.domain, strand=k.strand) for k in s.skills]


def cmd_learners_list(args: argparse.Namespace) -> int:
    from sqlalchemy.orm import Session

    from flashtap.learners import db, store

    _utf8()
    engine = db.open_engine()
    with Session(engine) as s:
        rows = store.list_learners(s)
    engine.dispose()
    for x in rows:
        last = x.last_played.date().isoformat() if x.last_played else "never"
        print(f"{x.id}  {x.nickname}  {x.attempts} round(s), last played {last}")
    if not rows:
        print("no learners yet: add one on the Learners screen")
    return 0


def cmd_rounds_make(args: argparse.Namespace) -> int:
    """The night job by hand (`engine/made.py`): a set for one learner, or for everyone who is due one. As
    `rounds rebuild SIZE` it is the rebuild in one of its three sizes (`made.rebuild`)."""
    from datetime import UTC, datetime

    from sqlalchemy.orm import Session

    from flashtap import kindstatus, settings, voice
    from flashtap.engine import made, marks, model
    from flashtap.learners import db, store
    from flashtap.player import journey
    from flashtap.templates import api as templates_api

    _utf8()
    engine = db.open_engine()
    try:
        with Session(engine) as s:
            names = {x.id: x.nickname for x in store.list_learners(s)}
            only = None
            if args.learner:
                only = [i for i, n in names.items() if args.learner in (i, n)]
                if not only:
                    print(f"no learner {args.learner}: `flashtap learners list` names them", file=sys.stderr)
                    return 1
            live = templates_api.live_ids(engine)
            size: str = getattr(args, "size", made.FULL)
            # Taking rounds out makes no clip, so strata-models is not asked.
            voiced = voice.made_voice() if size != made.WITHDRAW else None
            try:
                done = made.rebuild(
                    s,
                    model.graph(),
                    journey.config(live if live is not None else kindstatus.live_modes(s)),
                    datetime.now(UTC),
                    size,
                    names=list(getattr(args, "template", None) or []),
                    only=only,
                    factor=settings.made_factor(),
                    floor=settings.made_floor(),
                    shares=made.parse_shares(settings.made_shares()),
                    hold=marks.parse_hold(settings.made_hold()),
                    voiced=voiced,
                )
            except ValueError as e:
                print(str(e), file=sys.stderr)
                return 1
    finally:
        engine.dispose()
    if size == made.WITHDRAW:
        pass
    elif voiced is None:
        print("strata-models does not answer: no clip was made or checked")
    else:
        v = voiced.result()
        print(f"voice: {v['lines']} lines, {v['made']} clips made")
    for d in done:
        c = d.counts()
        if d.size == made.WITHDRAW:
            print(f"{names[d.learner_id]}: {d.status}, {d.withdrawn} withdrawn")
        else:
            kept = "kept" if d.size == made.QUICK and d.wanted == 0 else "carried"  # a quick rebuild stays in its set
            print(f"{names[d.learner_id]}: {d.status}, {c['made']} made, {c['carried']} {kept}, {c['dropped']} dropped")
        for kind in d.stuck:
            print(f"  stuck {kind}: not made; the kinds it rests on are made in its place")
        for kind in d.known:
            print(f"  known {kind}: made only to open a sitting, if at all; no review is due")
        for kind, why in sorted(d.dropped.items()):
            print(f"  dropped {kind}: {why[0]}")
        if d.reason:
            print(f"  {d.reason}")
    if not done:
        print("no learner is due a set" if size == made.FULL else "no learners yet")
    return 1 if any(d.status == made.FAILED for d in done) else 0


def cmd_rounds_due(args: argparse.Namespace) -> int:
    """The made rounds waiting for a review (`engine/madereview.py`), by template: what strata-agent's round review
    reads to know which kits to make."""
    import json

    from sqlalchemy.orm import Session

    from flashtap.engine import madereview
    from flashtap.learners import db

    _utf8()
    engine = db.open_engine()
    try:
        with Session(engine) as s:
            wanted = madereview.due(s)
    finally:
        engine.dispose()
    if args.json:
        print(json.dumps([w.model_dump() for w in wanted]))
        return 0
    for w in wanted:
        print(f"{w.template_id}@{w.version}: {len(w.rounds)} rounds ({w.rounds_arg})")
    if not wanted:
        print("no made round is waiting for a review")
    return 0


def cmd_rounds_reviewed(args: argparse.Namespace) -> int:
    """Take in reviews of made rounds (`madereview.record`): a JSON list of reviews, each naming its template, version,
    the rounds its kit held and the findings."""
    import json
    from datetime import UTC, datetime
    from pathlib import Path

    from pydantic import TypeAdapter, ValidationError
    from sqlalchemy.orm import Session

    from flashtap.engine import madereview
    from flashtap.learners import db

    _utf8()
    try:
        raw = json.loads(Path(args.file).read_text(encoding="utf-8"))
        reviews = TypeAdapter(list[madereview.Review]).validate_python(raw)
    except (OSError, ValueError, ValidationError) as e:
        print(f"flashtap rounds: {e}", file=sys.stderr)
        return 2
    engine = db.open_engine()
    try:
        with Session(engine) as s:
            done = madereview.record(s, datetime.now(UTC), reviews)
    finally:
        engine.dispose()
    c = done.counts()
    print(f"{c['clean']} clean, {c['minor']} with minor findings, {c['major']} withdrawn, {c['unknown']} not waiting")
    for key, why in sorted(done.dropped.items()):
        print(f"  withdrawn {key}: {why[0]}")
    return 0


def cmd_rounds_withdrawn(args: argparse.Namespace) -> int:
    """The made rounds a review withdrew in the last three days, each with its findings (`engine/putback.py`)."""
    import json

    from sqlalchemy.orm import Session

    from flashtap.engine import putback
    from flashtap.learners import db, store

    _utf8()
    engine = db.open_engine()
    try:
        with Session(engine) as s:
            rows = putback.withdrawn(s, store.now())
    finally:
        engine.dispose()
    if args.json:
        print(json.dumps([r.model_dump(mode="json") for r in rows]))
        return 0
    for r in rows:
        step = "" if r.level is None else f", step {r.level + 1}"
        print(f"{r.made}  {r.template_id or r.mode}{step}, seed {r.seed}, in {r.sets} sets")
        for f in r.findings:
            print(f"  {f.severity}: {' '.join(x for x in (f.title, f.body) if x)}")
        if r.barred:
            print(f"  It cannot be put back. {r.barred}")
    if not rows:
        print("no review withdrew a made round in the last three days")
    return 0


def cmd_rounds_restore(args: argparse.Namespace) -> int:
    """Put rounds a review withdrew back in the sets in play (`putback.restore`). One that cannot be does not stop the
    rest; exit 1 when there was one."""
    from sqlalchemy.orm import Session

    from flashtap.engine import putback
    from flashtap.learners import db, store

    _utf8()
    failed = 0
    engine = db.open_engine()
    try:
        with Session(engine) as s:
            for made_id in args.made:
                try:
                    done = putback.restore(s, store.now(), made_id)
                except (KeyError, ValueError) as e:
                    failed = 1
                    print(f"flashtap rounds: {made_id}: {e.args[0]}", file=sys.stderr)
                    continue
                already = f", already in {done.already}" if done.already else ""
                print(f"{done.template_id or done.mode}: back in {done.restored} sets{already}")
    finally:
        engine.dispose()
    return failed


def cmd_rounds_report(args: argparse.Namespace) -> int:
    """The weekly report (`engine/weekly.py`): printed here and never committed, since it names learners."""
    from sqlalchemy.orm import Session

    from flashtap.engine import weekly
    from flashtap.learners import db, store

    _utf8()
    try:
        weekly.check_days(args.days)  # asked here, before the database is opened
    except ValueError as e:
        print(f"--{e}", file=sys.stderr)
        return 2
    with Session(db.open_engine()) as s:
        found = weekly.report(s, store.now(), days=args.days)
    print(found.model_dump_json(indent=2) if args.json else "\n".join(weekly.lines(found)))
    return 0


def cmd_rounds_watch(args: argparse.Namespace) -> int:
    """The templates on watch (`engine/watch.py`): each one's counted answers and when it entered. With `--settle`,
    first make live or pull those whose answers say so, as the night job does."""
    from sqlalchemy.orm import Session

    from flashtap import voice
    from flashtap.engine import watch
    from flashtap.learners import db, store

    _utf8()
    engine = db.open_engine()
    with Session(engine) as s:
        if args.settle:
            for what, ids in watch.settle(engine, s, store.now(), voice_store=voice.Store(voice.home())).items():
                print(f"{what}: {', '.join(ids) or 'none'}")
        rows = watch.rows(s, engine, store.now())
        for st, since, late in rows:
            print(
                f"{st.template_id}@{st.version}: {st.right} of {st.answers} right (chance {st.chance:.0%}, "
                f"{st.left_out} left out), on watch since {since.date().isoformat() if since else 'tonight'}"
                + (", over three weeks" if late else "")
            )
        if not rows:
            print("Nothing is on watch.")
    engine.dispose()
    return 0


def cmd_rounds_not_this(args: argparse.Namespace) -> int:
    """A grown-up's "Not this" for a template (`watch.not_this`): its unplayed rounds leave every set, and one on
    watch is pulled back to draft."""
    from sqlalchemy.orm import Session

    from flashtap.engine import watch
    from flashtap.learners import db, store

    if args.note is not None and len(args.note) > watch.NOTE_MAX:
        print(f"flashtap rounds: A note is at most {watch.NOTE_MAX} characters.", file=sys.stderr)
        return 1
    engine = db.open_engine()
    try:
        with Session(engine) as s:
            done = watch.not_this(engine, s, args.template, store.now(), note=args.note)
    except KeyError as e:
        print(f"flashtap rounds: {e.args[0]}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print(f"{args.template}: " + ("pulled from watch" if done["pulled"] else f"{done['withdrawn']} rounds withdrawn"))
    return 0


def cmd_rounds_made(args: argparse.Namespace) -> int:
    """Each learner's set in play: when it was made and what is left of it, by area."""
    from collections import Counter

    from sqlalchemy.orm import Session

    from flashtap.engine import made
    from flashtap.learners import db, store

    _utf8()
    engine = db.open_engine()
    with Session(engine) as s:
        for x in store.list_learners(s):
            cur = made.current(s, x.id)
            if cur is None:
                print(f"{x.nickname}: no set yet")
                continue
            rows = made.rounds_of(s, cur.id, made.UNPLAYED)
            left = Counter(r.area for r in rows)
            areas = ", ".join(f"{a} {n}" for a, n in sorted(left.items())) or "none"
            read = Counter(r.review for r in made.rounds_of(s, cur.id) if r.review)
            reviews = "; review: " + ", ".join(f"{k} {n}" for k, n in sorted(read.items())) if read else ""
            marked = f"; {sum(r.watch for r in rows)} on watch, {sum(r.negative for r in rows)} negative"
            print(
                f"{x.nickname}: made {cur.made_at.date().isoformat()}, {sum(left.values())} unplayed ({areas}{marked}){reviews}"
            )
    engine.dispose()
    return 0


def _exact_rounds(text: str) -> list[tuple[int, int]]:
    """`0:123,1:456` as (step, seed) for `kinds kit --rounds`."""
    out: list[tuple[int, int]] = []
    for part in text.split(","):
        bits = part.strip().split(":")
        if len(bits) != 2 or not all(b.isascii() and b.isdigit() for b in bits):
            raise argparse.ArgumentTypeError(f"{part!r} is not step:seed")
        out.append((int(bits[0]), int(bits[1])))
    return out


def cmd_kinds_mark(args: argparse.Namespace) -> int:
    """Mark an answer to a round of a template review kit: what a reviewer without Flashtap's code calls."""
    import json
    from pathlib import Path

    from flashtap import reviewkit

    _utf8()
    try:
        given: object = json.loads(args.response)
        if not isinstance(given, dict):
            raise ValueError("the response is a JSON object")
        response = cast("dict[str, Any]", given)
        print(json.dumps(reviewkit.mark(Path(args.kit), args.round, response)))
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"flashtap kinds: {e}", file=sys.stderr)
        return 2
    return 0


def cmd_kinds_status(args: argparse.Namespace) -> int:
    from sqlalchemy.orm import Session

    from flashtap import kindstatus
    from flashtap.learners import db

    _utf8()
    engine = db.open_engine()
    with Session(engine) as s:
        rows = kindstatus.statuses(s)
    engine.dispose()
    for x in rows:
        if args.only is None or x.status == args.only:
            print(f"{x.status:5}  {x.mode.value:44} {x.right:5} right  {x.name}")
    live = sum(1 for x in rows if x.status == "live")
    print(f"{live} live, {len(rows) - live} draft")
    return 0


def cmd_kinds_kit(args: argparse.Namespace) -> int:
    """Write a review kit for each kind or DB/file `RoundTemplate` (src/flashtap/reviewkit.py, docs/round-review.md)."""
    import json
    from pathlib import Path

    from pydantic import ValidationError
    from strata_python.templates import RoundTemplate
    from strata_python.templates.store import TemplateStore

    from flashtap import reviewkit
    from flashtap.learners import db as learner_db
    from flashtap.learners import models

    _utf8()
    if args.rounds is not None and not (args.template or args.template_file):
        print("--rounds names rounds of a template: give --template or --template-file", file=sys.stderr)
        return 2
    out = Path(args.out)
    if args.template and args.template_file:
        print("flashtap kinds: pass --template or --template-file, not both", file=sys.stderr)
        return 2
    if args.template_file:
        try:
            raw = json.loads(Path(args.template_file).read_text(encoding="utf-8"))
            spec = RoundTemplate.model_validate(raw)
        except (OSError, ValueError, ValidationError) as e:
            print(f"flashtap kinds: {e}", file=sys.stderr)
            return 2
        eng = learner_db.open_engine()
        try:
            folder = reviewkit.make_template(spec, out, seeds=args.seeds, engine=eng, exact=args.rounds)
        except (OSError, ValueError, KeyError) as e:
            print(f"flashtap kinds: {e}", file=sys.stderr)
            return 2
        finally:
            eng.dispose()
        print(f"{folder.name}: {reviewkit.describe(json.loads((folder / 'kit.json').read_text(encoding='utf-8')))}")
        return 0
    if args.template:
        try:
            tid, ver = reviewkit.parse_template_ref(args.template)
        except ValueError as e:
            print(f"flashtap kinds: {e}", file=sys.stderr)
            return 2
        eng = learner_db.open_engine()
        try:
            store = TemplateStore(eng, models.TEMPLATES)
            row = store.get_template(tid)
            if row is None:
                print(f"flashtap kinds: no template {tid!r} in the database", file=sys.stderr)
                return 2
            chosen_ver = ver if ver is not None else (row.live_version or row.latest_version)
            stored = store.get_version(tid, chosen_ver)
            if stored is None:
                print(f"flashtap kinds: no version {chosen_ver} for template {tid!r}", file=sys.stderr)
                return 2
            folder = reviewkit.make_template(
                stored.spec,
                out,
                version=stored.version,
                status=row.status,
                seeds=args.seeds,
                engine=eng,
                exact=args.rounds,
            )
        except (OSError, ValueError, KeyError) as e:
            print(f"flashtap kinds: {e}", file=sys.stderr)
            return 2
        finally:
            eng.dispose()
        print(f"{folder.name}: {reviewkit.describe(json.loads((folder / 'kit.json').read_text(encoding='utf-8')))}")
        return 0
    try:
        modes = reviewkit.parse_modes(args.modes)
    except ValueError as e:
        print(f"flashtap kinds: {e}", file=sys.stderr)
        return 2
    for folder in reviewkit.make(modes, out, seeds=args.seeds):
        print(f"{folder.name}: {reviewkit.describe(json.loads((folder / 'kit.json').read_text(encoding='utf-8')))}")
    return 0


def cmd_kinds_sources(args: argparse.Namespace) -> int:
    """Write the material a spec/template author may read for a kind as <out>/sources.json."""
    import json
    from pathlib import Path

    from pydantic import ValidationError
    from strata_python.templates import RoundTemplate
    from strata_python.templates.store import TemplateStore

    from flashtap import kitsources, reviewkit
    from flashtap.learners import db as learner_db
    from flashtap.learners import models

    _utf8()
    out = Path(args.out)
    got: list[dict[str, Any]]
    if args.skill:
        if args.mode or args.template_file:
            print("flashtap kinds: --skill is for a template that does not exist yet: give it alone", file=sys.stderr)
            return 2
        try:
            got = kitsources.sources_for_skills(args.skill)
        except ValueError as e:
            print(f"flashtap kinds: {e}", file=sys.stderr)
            return 2
    elif args.template_file:
        try:
            raw = json.loads(Path(args.template_file).read_text(encoding="utf-8"))
            spec = RoundTemplate.model_validate(raw)
        except (OSError, ValueError, ValidationError) as e:
            print(f"flashtap kinds: {e}", file=sys.stderr)
            return 2
        got = kitsources.sources_for_template(spec)
    else:
        try:
            if not args.mode:
                raise ValueError("pass a kind/template id or --template-file")
            try:
                (mode,) = reviewkit.parse_modes([args.mode])
            except ValueError:
                eng = learner_db.open_engine()
                try:
                    store = TemplateStore(eng, models.TEMPLATES)
                    row = store.get_template(args.mode)
                    if row is None:
                        raise ValueError(f"{args.mode!r} is not a known kind or DB template") from None
                    chosen_ver = row.live_version or row.latest_version
                    stored = store.get_version(args.mode, chosen_ver)
                    if stored is None:
                        raise ValueError(f"no version {chosen_ver} for template {args.mode!r}") from None
                    got = kitsources.sources_for_template(stored.spec, version=stored.version, status=row.status)
                finally:
                    eng.dispose()
            else:
                got = kitsources.sources(mode)
        except ValueError as e:
            print(f"flashtap kinds: {e}", file=sys.stderr)
            return 2
    out.mkdir(parents=True, exist_ok=True)
    (out / "sources.json").write_text(json.dumps(got, indent=1, ensure_ascii=False), encoding="utf-8")
    for s in got:
        print(f"{s['name']}: {len(s['text'])} characters")
    return 0


def cmd_kinds_set(args: argparse.Namespace) -> int:
    from sqlalchemy.orm import Session

    from flashtap import kindstatus
    from flashtap.learners import db
    from flashtap.mechanics import Mode

    try:
        modes = [Mode(m) for m in args.modes]
    except ValueError as e:
        print(f"flashtap kinds: {e}", file=sys.stderr)
        return 2
    engine = db.open_engine()
    try:
        with Session(engine) as s:
            kindstatus.set_status(s, modes, args.status, args.note)
    except ValueError as e:
        print(f"flashtap kinds: {e}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print(f"{len(modes)} kind(s) now {args.status}; sessions started from now on use them")
    return 0


def cmd_kinds_seed(args: argparse.Namespace) -> int:
    from sqlalchemy.orm import Session

    from flashtap import kindstatus
    from flashtap.learners import db

    engine = db.open_engine()
    try:
        with Session(engine) as s:
            live, draft = kindstatus.seed(s, args.min_right)
    except ValueError as e:
        print(f"flashtap kinds: {e}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print(f"{live} kind(s) live ({args.min_right} or more right answers), {draft} draft")
    return 0


def cmd_learners_rebuild(args: argparse.Namespace) -> int:
    """Rebuild the estimates in an export from its events (the PR 4 exit criterion: the log reproduces them exactly).
    Exit 1 and name each difference when it does not."""
    from flashtap.learners import store

    _utf8()
    saved = store.Export.model_validate_json(Path(args.export).read_text(encoding="utf-8"))
    problems = store.rebuild(saved, _skills() if args.current_packs else None)
    same, remade = _replay(saved)
    for line in [*problems, *remade]:
        print(line)
    if problems or remade:
        print(
            f"{len(problems) + len(remade)} difference(s) rebuilding {len(saved.events)} event(s) and {len(saved.decisions)} decision(s)"
        )
        return 1
    print(f"ok: {len(saved.events)} event(s) rebuild the {len(saved.skills)} skill estimates exactly")
    if saved.decisions:
        print(f"ok: {same} engine decision(s) remade exactly")
    # The picker's choices are counted apart: they are not remade (`engine/replay.py`), so they are not "exact".
    picked = sum(not d.policy.startswith("utility@") for d in saved.decisions)
    if picked:
        print(f"{picked} picked round(s) not remade: an export does not carry the made set they were drawn from")
    return 0


def _replay(saved: "store.Export") -> tuple[int, list[str]]:
    from flashtap.engine import model, replay
    from flashtap.templates import native_body

    starts = {x.id: (x.started_at, x.config) for x in saved.sessions}
    templates = native_body.load_active_runtime_templates()
    return replay.replay(saved.events, saved.decisions, starts, model.graph(), templates=templates)


def cmd_engine_simulate(args: argparse.Namespace) -> int:
    """The plan's exit test (PR 5): exit 1 when the engine's model does not beat the rule baseline on held-out learners."""
    from flashtap.engine import simulate

    r = simulate.report(args.learners, args.sessions, args.seed)
    if args.json:
        print(r.model_dump_json(indent=1))
    else:
        for line in simulate.describe(r):
            print(line)
    return 0 if r.beats_rule else 1


def _seeds(text: str) -> int:
    n = _positive(text)
    if n > 8:
        raise argparse.ArgumentTypeError(f"at most 8 rounds per step, not {n}")
    return n


def _positive(text: str) -> int:
    n = int(text)
    if n < 1:
        raise argparse.ArgumentTypeError(f"must be at least 1, not {n}")
    return n


def cmd_engine_compare(args: argparse.Namespace) -> int:
    """Pickers on simulated learners who can refuse a round (engine/compare.py, docs/choosers.md)."""
    from flashtap.engine import compare

    results = [
        compare.compare(p, s, args.learners, args.sessions, seed)
        for p in args.picker or compare.PICKERS
        for s in args.setting or compare.SETTINGS
        for seed in range(1, args.seeds + 1)
    ]
    if args.json:
        print("[" + ",".join(r.model_dump_json() for r in results) + "]")
    else:
        for line in compare.table(results):
            print(line)
    return 0


def cmd_engine_fit(args: argparse.Namespace) -> int:
    """Fit the learned weights from the learner records and check them offline (engine/learned.py); with `--write`,
    save the fit beside the settings, where new sessions take it from if the check passed. Exit 0 either way: a fit
    that is not served yet is the expected state while there are few answers."""
    from sqlalchemy.orm import Session

    from flashtap.engine import learned, model, simulate
    from flashtap.learners import db

    _utf8()
    engine = db.open_engine()
    with Session(engine) as s:
        rows = learned.rows_from(s, model.graph(), args.horizon)
    engine.dispose()
    f = simulate.guard(learned.make(rows, datetime.now(UTC), args.horizon, args.strength))
    if args.json:
        print(f.model_dump_json(indent=1))
    else:
        for line in learned.describe(f):
            print(line)
    if args.write:
        print(f"written to {learned.write(f, Path(settings.SETTINGS.home()))}")
    return 0


def cmd_engine_simulate_learned(args: argparse.Namespace) -> int:
    """The learned weights on simulated learners: fitted from one group, checked offline, played against the
    hand-set weights on another (engine/simulate.py `learned_report`)."""
    from flashtap.engine import simulate

    r = simulate.learned_report(
        args.learners, args.sessions, args.seed, args.horizon, args.strength, proxy=not args.truth
    )
    if args.json:
        print(r.model_dump_json(indent=1))
    else:
        for line in simulate.describe_learned(r):
            print(line)
    return 0


def cmd_player_import(args: argparse.Namespace) -> int:
    """Import a Flashtap player activity file into the learner records (docs/player.md). Exit 1 when any record was
    refused or judged otherwise by the player, so the sync that runs it stops to be looked at."""
    from sqlalchemy.orm import Session

    from flashtap.learners import db
    from flashtap.player import activity

    _utf8()
    saved = activity.Records.model_validate_json(Path(args.activity).read_text(encoding="utf-8"))
    engine = db.open_engine()
    with Session(engine) as s:
        done = activity.import_activity(s, saved)
    engine.dispose()
    if args.json:
        print(done.model_dump_json(indent=2))
    else:
        print(f"{done.attempts} answer(s) and {done.events} move(s) logged, {done.duplicates} already logged")
        for r in done.refused:
            print(f"refused {r.event_id}: {r.reason}")
        for e in done.disagreed:
            print(f"judged otherwise by the player: {e} (Flashtap's judgement stands)")
    return 0 if done.clean else 1


def cmd_player_journey(args: argparse.Namespace) -> int:
    """Make a learner's next journey for the player (player/journey.py): print what it holds, write it with `--out`.
    Exit 1 when a line it may say has no generated clip, as the sync then keeps the journey live before it."""
    from sqlalchemy.orm import Session

    from flashtap.learners import db
    from flashtap.player import sync

    _utf8()
    engine = db.open_engine()
    try:
        with Session(engine) as s:
            j = sync.build_journey(s, args.learner, datetime.now(UTC), per_step=args.per_step)
    except KeyError as e:
        print(e.args[0], file=sys.stderr)
        return 2
    finally:
        engine.dispose()
    if args.out:
        Path(args.out).write_text(j.model_dump_json(), encoding="utf-8")
    r = j.rule
    print(f"journey {j.id} for {j.nickname}, from {j.evidence} counted answer(s)")
    print(f"rule: up after {r.up_after} right, down after {r.down_after} missed")
    for t in j.topics:
        print(f"  {t.title}: {t.why.value}, from step {t.start + 1} of {len(t.steps)} ({t.skill_title})")
    for t in j.reviews:
        print(f"  review {t.title}: step {t.start + 1} ({t.skill_title})")
    c = j.clips
    print(f"clips: {len(c.files)} of {len(c.files) + len(c.missing)} line(s) voiced")
    for line, why in c.missing.items():
        print(f"missing clip ({why}): {line}")
    return 0 if c.ready else 1


def cmd_player_sync(args: argparse.Namespace) -> int:
    """Pull the player's answers into the log; with --full, then push learners, clips and journeys (player/sync.py).
    Exit 1 when something needs a person (a record refused or judged otherwise, a journey kept back), 2 when the
    player is not configured or could not be reached, so a timer that runs it shows the failure."""
    from sqlalchemy.orm import Session

    from flashtap.learners import db
    from flashtap.player import sync

    _utf8()
    try:
        player = sync.configured()
        engine = db.open_engine()
        try:
            with Session(engine) as s:
                done = sync.sync(player, s, datetime.now(UTC), full=args.full)
        finally:
            engine.dispose()
    except (sync.NotConfigured, sync.HttpError) as e:
        print(e, file=sys.stderr)
        return 2
    if args.json:
        print(done.model_dump_json(indent=2))
    else:
        for line in sync.describe(done):
            print(line)
    return 0 if done.clean else 1


def cmd_player_clear_password(args: argparse.Namespace) -> int:
    """Let a learner's name be claimed again on the player, with a new password chosen at its next sign-in."""
    from sqlalchemy.orm import Session

    from flashtap.learners import db
    from flashtap.player import sync

    try:
        player = sync.configured()
        engine = db.open_engine()
        try:
            with Session(engine) as s:
                who = sync.clear_password(player, s, args.nickname)
        finally:
            engine.dispose()
    except KeyError as e:
        print(e.args[0], file=sys.stderr)
        return 1
    except (sync.NotConfigured, sync.HttpError) as e:
        print(e, file=sys.stderr)
        return 2
    print(f"{who.nickname} chooses a new password at their next sign-in on the player; their devices are signed out")
    return 0


def cmd_player_rehearse(args: argparse.Namespace) -> int:
    """Simulated learners playing their journeys through the step rule's twin (player/rehearse.py)."""
    from flashtap.player import rehearse
    from flashtap.player.rule import Rule

    rule = None if args.up_after is None else Rule(up_after=args.up_after, down_after=args.down_after)
    r = rehearse.rehearse(args.learners, args.sessions, args.rounds, args.seed, rule)
    if args.json:
        print(r.model_dump_json(indent=1))
    else:
        for line in rehearse.describe(r):
            print(line)
    return 0


def voice_default() -> str:
    from flashtap.voice import DEFAULT_VOICE

    return DEFAULT_VOICE


def cmd_voice_lines(args: argparse.Namespace) -> int:
    from flashtap import voice

    _utf8()
    have = voice.Store(voice.home()).read().clips
    for line in voice.lines():
        said = voice.parts(line, have)  # its own clip, or a head and a tail (voice.split)
        if args.missing and said is not None:
            continue
        how = "missing" if said is None else have[said[0]].source if len(said) == 1 else "joined"
        print(f"{how:9}  {line}")
    return 0


def cmd_voice_status(args: argparse.Namespace) -> int:
    from flashtap import voice

    _utf8()
    store = voice.Store(voice.home())
    have = store.read().clips
    wanted = voice.lines()
    sentences = [x for x in wanted if voice.phoneme_of(x) is None]
    sounds = [x for x in wanted if voice.phoneme_of(x) is not None and "@" not in x]
    blends = [x for x in wanted if voice.phoneme_of(x) is not None and "@" in x]
    print(f"voice clips in {store.root}")
    print(f"  sentences: {sum(voice.parts(x, have) is not None for x in sentences)} of {len(sentences)} are voiced")
    print(f"  sounds:    {sum(x in have for x in sounds)} of {len(sounds)} have a clip")
    if blends:
        print(
            f"  blends:    {sum(x in have for x in blends)} of {len(blends)} made (voice build joins them from the sounds)"
        )
    missing = [x for x in sounds if x not in have]
    if missing:
        print(f"  sounds not made yet (voice build): {' '.join(missing)}")
    recorded = [x for x in sounds if x in have and have[x].source == "recorded"]
    if recorded:
        print(f"  recorded on the Sounds screen: {' '.join(recorded)}")
    voices = sorted({c.voice for c in have.values()})
    if voices:
        print(f"  voices: {', '.join(voices)}")
    return 0


def cmd_voice_build(args: argparse.Namespace) -> int:
    from flashtap import voice

    _utf8()
    from flashtap import jobs

    store = voice.Store(voice.home())
    wanted = voice.wanted(jobs.nicknames(), None, jobs.story_lines())
    if args.only == "sounds":
        wanted = [x for x in wanted if voice.phoneme_of(x) is not None]
        wanted.sort(
            key=lambda x: "@" in x
        )  # blends join the sounds' clips, so they come after the sounds, limit or not
    elif args.only == "sentences":
        wanted = [x for x in wanted if voice.phoneme_of(x) is None]
    if args.limit:
        wanted = wanted[: args.limit]
    r = voice.build(
        store,
        wanted,
        voice=args.voice,
        model=args.model,
        force=args.force,
        now=voice.speak_settings(args.model),
        say=print,
    )
    print(f"made {len(r.made)}, kept {len(r.kept)}, failed {len(r.failed)}")
    return 1 if r.failed else 0


def cmd_voice_sounds(args: argparse.Namespace) -> int:
    from flashtap import soundclips, voice

    _utf8()
    store = voice.Store(voice.home())
    if args.missing:
        print("\n".join(soundclips.missing(store)) or "every sound has a recording")
        return 0
    r = soundclips.fetch(store)
    for line, why in r.failed.items():
        print(f"failed  {line}: {why}")
    print(f"fetched {len(r.made)}, failed {len(r.failed)}")
    return 1 if r.failed else 0


def sentences_per_word() -> int:
    from flashtap import sentences

    return sentences.PER_WORD


def cmd_talk_write(args: argparse.Namespace) -> int:
    from flashtap import talk, voice

    _utf8()
    w = talk.write(talk.Store(voice.home()), args.moment or None, say=print)
    for key, why in w.refused.items():
        for line in why:
            print(f"refused  {key}: {line}")
    print(f"wrote {sum(w.added.values())}, {len(w.full)} moments full, failed {len(w.failed)}")
    if any(w.added.values()):
        print("run `flashtap voice build` (or restart the server) to say them in the recorded voice")
    return 1 if w.failed else 0


def cmd_words_sentences(args: argparse.Namespace) -> int:
    from flashtap import content, sentences, snapshots

    _utf8()
    path = content.PACKS / "sentences.toml"
    table, version = sentences.read(path)
    r = content.load()
    if r.words:
        many = {w.id: (w.word, plural_of(w.word, w.plural)) for w in r.words.values() if w.category != "shapes"}
        others = {x for w in r.words.values() for x in (w.word, plural_of(w.word, w.plural))}
        kinds = {x.word: x.category for x in r.words.values() if x.category != "things"}
    else:
        raw_words = snapshots.load_picture_words()
        many = {
            snapshots.legacy_word_id(w): (w.word, plural_of(w.word, w.plural))
            for w in raw_words
            if snapshots.legacy_category(w.category, w.tier) != "shapes"
        }
        others = {x for w in raw_words for x in (w.word, plural_of(w.word, w.plural))}
        kinds = {w.word: cat for w in raw_words if (cat := snapshots.legacy_category(w.category, w.tier)) != "things"}
    only = set(args.word or [])
    todo = {i: v for i, v in many.items() if not only or i in only}
    new, w = sentences.write(table, todo, others, per_word=args.per, kinds=kinds, say=print)
    for line in w.refused:
        print(f"refused  {line}")
    added = sum(w.added.values())
    if added:
        path.write_text(sentences.render(new, version + 1), encoding="utf-8")
        print(
            f"wrote {added} sentences into {path.name} (version {version + 1}); run `flashtap content check`, then the tests"
        )
    else:
        print("nothing added")
    return 1 if w.failed else 0


def cmd_talk_list(args: argparse.Namespace) -> int:
    from flashtap import talk, voice

    _utf8()
    book = talk.Store(voice.home()).read()
    for key, m in talk.moments().items():
        if args.moment and key not in args.moment:
            continue
        print(f"{key}  (fixed: {m.fixed or 'none'})")
        for w in book.lines.get(key, []):
            print(f"  {w.text}")
    return 0


def cmd_talk_strike(args: argparse.Namespace) -> int:
    from flashtap import talk, voice

    _utf8()
    n = talk.Store(voice.home()).strike(args.line)
    print(f"struck from {n} moments; it is never written again" if n else "not a written line; struck for the future")
    return 0


def _story_store() -> "StoryStore":
    from flashtap import stories
    from flashtap.learners import db as learner_db

    return stories.store(learner_db.open_engine())


def cmd_stories_write(args: argparse.Namespace) -> int:
    import json

    from strata_python.tasks import Conflict

    from flashtap import stories

    _utf8()
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    st = _story_store()
    try:
        result = stories.write(st, args.id, spec, band=args.band, n=args.n)
    except Conflict as e:
        print(e)
        return 1
    if result is None:
        print("no draft: is strata-models up, with the story roles?")
        return 1
    for c in result.candidates:
        print(f"round {c.round}  {c.source:9}  total {c.total:.3f}{'  <- best' if c is result.winner else ''}")
    return 0


def cmd_stories_import(args: argparse.Namespace) -> int:
    import json

    from flashtap import stories

    _utf8()
    files = sorted(f for p in args.packs for f in ([*Path(p).glob("*.json")] if Path(p).is_dir() else [Path(p)]))
    st = _story_store()
    for f in files:
        cid = stories.import_pack(st, json.loads(f.read_text(encoding="utf-8")), band=args.band)
        print(f"{f.stem}: {'already has attempts' if cid is None else f'kept as attempt {cid}'}")
    return 0


def cmd_stories_pictures(args: argparse.Namespace) -> int:
    """Record which listening stories have an approved strata-etch picture (`flashtap.storypictures`)."""
    from flashtap import storypictures
    from flashtap.learners import db as learner_db
    from flashtap.templates.overlays import load_db_overlays

    _utf8()
    url = args.etch or os.environ.get("FLASHTAP_ETCH_URL", "")
    if not url:
        raise SystemExit("Say where strata-etch is: --etch URL, or FLASHTAP_ETCH_URL.")
    eng = learner_db.open_engine()
    try:
        stories = [o.id for o in load_db_overlays(eng, overlay_kind="story")]
    finally:
        eng.dispose()
    held = storypictures.record(url, stories)
    print(f"{len(held)} of {len(stories)} stories have an approved picture")
    if left := sorted(set(stories) - set(held)):
        print(f"none yet: {', '.join(left)}")
    return 0


def cmd_pictures_colours(args: argparse.Namespace) -> int:
    """Copy the colours strata-etch records for the picture words into the package (`flashtap.picturecolours`)."""
    from strata_python.clients.etch import EtchClient

    from flashtap import lexicon, picturecolours

    _utf8()
    url = args.etch or os.environ.get("FLASHTAP_ETCH_URL", "")
    if not url:
        raise SystemExit("Say where strata-etch is: --etch URL, or FLASHTAP_ETCH_URL.")
    before = picturecolours.colours()
    pictures = {t.picture for t in lexicon.words().all}
    found = picturecolours.fetch(EtchClient(url, app="flashtap"), pictures)
    print(f"{len(found)} of {len(pictures)} picture words have a colour")
    for ref in sorted(before.keys() | found.keys()):
        if before.get(ref) != found.get(ref):
            print(f"{ref}: {before.get(ref, 'none')} -> {found.get(ref, 'none')}")
    print(f"{len(picturecolours.fetch_paints(url, pictures))} picture words can be painted another colour")
    return 0


def cmd_stories_export(args: argparse.Namespace) -> int:
    import tomllib

    from flashtap import stories

    _utf8()
    out = Path(args.out) if args.out else Path(content.__file__).parent.parent / "packs" / stories.PACK_FILE
    try:
        found = stories.export_stories(_story_store(), status=args.status, ids=args.ids)
    except ValueError as e:
        raise SystemExit(f"export: {e}") from e
    old = tomllib.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    version = int(old.get("version", 1))
    if out.exists() and out.read_text(encoding="utf-8") != stories.render_pack(found, version):
        version += 1  # a pack's version rises with every change to its content, so a round names what it was built from
    text = stories.render_pack(found, version)
    if problems := stories.check_pack(text):
        raise SystemExit("export: the pack would not load, so the file is left as it was:\n  " + "\n  ".join(problems))
    out.write_text(text, encoding="utf-8")
    print(f"{len(found)} stories written to {out} (version {version})")
    return 0


def cmd_lessons_import(args: argparse.Namespace) -> int:
    """Keep `strata-agent lesson` output (JSON files or folders) in `packs/lessons-heard.toml`, with the specs' skill titles."""
    import json
    import tomllib

    from flashtap import lessons
    from flashtap.content import bundle

    _utf8()
    files = [f for p in args.lessons for f in (sorted(Path(p).glob("*.json")) if Path(p).is_dir() else [Path(p)])]
    found = [json.loads(f.read_text(encoding="utf-8")) for f in files]
    specs: dict[str, dict[str, Any]] = {}
    for f in sorted(Path(args.specs).glob("*.json")) if args.specs else []:
        spec = json.loads(f.read_text(encoding="utf-8"))
        specs[str(spec["skill"])] = spec
    out = Path(args.out) if args.out else Path(content.__file__).parent.parent / "packs" / lessons.PACK_FILE
    if out.exists():  # a lesson already kept stays unless a new file has its id
        old = tomllib.loads(out.read_text(encoding="utf-8"))
        ids = {str(x["id"]) for x in found}
        found += [json.loads(x["lesson"]) for x in old.get("lessons", []) if x["id"] not in ids]
        back = {
            v: k for k, v in bundle.load_ids().skills.items()
        }  # the pack's skills are Flashtap ids; specs are by research id
        for s in old.get("skills", []):
            specs.setdefault(
                back.get(str(s["id"]), str(s["id"])), {"title": s["title"], "description": s.get("description", "")}
            )
    ids = dict(bundle.load_ids().skills)
    own = {
        s.id
        for p in bundle.build(Path(content.__file__).parent.parent / "packs")[0].packs
        if p.pack != lessons.PACK_ID
        for s in p.skills
    }
    version = int(tomllib.loads(out.read_text(encoding="utf-8")).get("version", 1)) if out.exists() else 1
    if out.exists() and out.read_text(encoding="utf-8") != lessons.render_pack(found, specs, version, ids, own):
        version += 1
    text = lessons.render_pack(found, specs, version, ids, own)
    if problems := lessons.check_pack(text):
        raise SystemExit("import: the pack would not load, so the file is left as it was:\n  " + "\n  ".join(problems))
    out.write_text(text, encoding="utf-8")
    print(f"{len(found)} lessons written to {out} (version {version})")
    return 0


def cmd_stories_list(args: argparse.Namespace) -> int:
    from flashtap import stories

    _utf8()
    st = _story_store()
    for s in st.find(status=args.status or None, band=args.band or None):
        row = stories.summary(s, st)
        print(f"{row['id']}  {row['status']}  band {row['band'] or '-'}  chosen {row['chosen']}  best {row['best']}")
    return 0


def cmd_stories_show(args: argparse.Namespace) -> int:
    _utf8()
    from flashtap import stories

    st = _story_store()
    used = stories.best(st, args.id)
    for c in st.candidates(args.id):
        score = f"{c.score.total:.3f}" if c.score else "unjudged"
        print(f"#{c.id}  round {c.round}  {c.source}  {score}{'  <- in use' if used and used.id == c.id else ''}")
    return 0


def cmd_stories_describe(args: argparse.Namespace) -> int:
    """Read a story's structure with strata-models (the candidate in use unless one is named) and say what it can feed."""
    _utf8()
    from flashtap import stories
    from flashtap.learners import db as learner_db

    engine = learner_db.open_engine()
    try:
        row = stories.describe(engine, stories.store(engine), args.id, args.candidate)
    except KeyError as e:
        print(f"{args.id}: {e.args[0]}")
        return 1
    finally:
        engine.dispose()
    if row is None:
        print(f"{args.id}: no reading (no candidate, or strata-models is away or failed)")
        return 1
    print(
        f"#{row.candidate}  structure {row.score:.2f}  supports: {', '.join(k for k, v in row.supports.items() if v) or 'nothing'}"
    )
    for p in row.problems:
        print(f"  - {p}")
    return 0


def cmd_stories_choose(args: argparse.Namespace) -> int:
    _utf8()
    if args.clear and args.candidate is not None:
        raise SystemExit("choose: give a candidate or --clear, not both")
    if not args.clear and args.candidate is None:
        raise SystemExit("choose: give a candidate or --clear")
    st = _story_store()
    st.choose(args.id, None if args.clear else args.candidate)
    print("choice cleared; the best candidate is used" if args.clear else f"chose candidate {args.candidate}")
    return 0


def cmd_templates_capabilities(args: argparse.Namespace) -> int:
    import json

    from flashtap.learners import db as learner_db
    from flashtap.templates import api as templates_api

    _utf8()  # schema text and prompts carry signs such as U+2212
    eng = learner_db.open_engine()
    try:
        out = templates_api.capabilities(eng)
    finally:
        eng.dispose()
    if args.json:
        print(out.model_dump_json(indent=2))
    else:
        for gen in out.generators:
            print(f"{gen['ref']}@{gen['version']}: {', '.join(gen['allowed_scoring'])}")
        print("inputs:", ", ".join(out.input_sources))
        print("snapshots:", json.dumps(out.snapshots, sort_keys=True))
    return 0


def cmd_templates_verify(args: argparse.Namespace) -> int:
    import json

    from flashtap import voice
    from flashtap.learners import db as learner_db
    from flashtap.templates import api as templates_api

    raw = json.loads(Path(args.file).read_text(encoding="utf-8"))
    _utf8()  # schema text and prompts carry signs such as U+2212
    eng = learner_db.open_engine()
    try:
        report = templates_api.verify_spec(
            eng,
            raw,
            mode=args.mode,
            seeds=args.seeds,
            voice_store=voice.Store(voice.home()),
        )
    finally:
        eng.dispose()
    if args.json:
        print(report.model_dump_json(indent=2))
    else:
        status = "ok" if report.ok else "failed"
        print(f"{report.template_id or args.file}: {status} ({report.mode}, {len(report.issues)} issue(s))")
        for iss in report.issues:
            print(f"  [{iss.severity}] {iss.code} {iss.path}: {iss.message}")
    return 0 if report.ok else 1


def cmd_templates_assets(args: argparse.Namespace) -> int:
    """What the templates name that is not there yet: the artwork to make before they can go to trial or live."""
    from strata_python.templates.store import TemplateStore

    from flashtap.learners import db as learner_db
    from flashtap.learners import models
    from flashtap.templates import wanted
    from flashtap.templates.seed import build_verification_context

    eng = learner_db.open_engine()
    try:
        store = TemplateStore(eng, models.TEMPLATES)
        assets = build_verification_context(eng).etch_assets or {}
        for row in store.list_templates():
            if row.status == "retired" or (args.template and row.id != args.template):
                continue
            versions = store.list_versions(row.id)
            if not versions:
                continue
            latest = max(versions, key=lambda v: v.version)
            items = wanted.missing(latest.spec.model_dump(mode="json"), assets)
            if not items:
                continue
            print(f"{row.id} (version {latest.version}): {', '.join(w.ref for w in items)}")
            if args.request:
                url = args.etch or os.environ.get("FLASHTAP_ETCH_URL", "")
                if not url:
                    raise ValueError("Say where strata-etch is: --etch URL, or FLASHTAP_ETCH_URL.")
                for name in wanted.request(url, row.id, items):
                    print(f"  asked for {name}")
    finally:
        eng.dispose()
    return 0


def cmd_templates_save(args: argparse.Namespace) -> int:
    """Verify a `RoundTemplate` JSON file in draft mode and save a new immutable version in the DB."""
    import json

    from flashtap.learners import db as learner_db
    from flashtap.templates import api as templates_api

    _utf8()
    try:
        raw_obj: Any = json.loads(Path(args.file).read_text(encoding="utf-8"))
        if not isinstance(raw_obj, dict):
            raise ValueError("template JSON must be an object with a non-empty 'id'")
        raw = cast("dict[str, Any]", raw_obj)
        if not raw.get("id"):
            raise ValueError("template JSON must be an object with a non-empty 'id'")
        template_id = str(raw["id"])
        body = templates_api.SaveVersionIn(
            spec=raw,
            author=args.author,
            author_run_id=args.author_run_id,
            note=args.note,
            seeds=args.seeds,
        )
    except (OSError, ValueError) as e:
        print(f"flashtap templates: {e}", file=sys.stderr)
        return 2
    eng = learner_db.open_engine()
    try:
        out, report = templates_api.save_version(eng, template_id, body)
    except ValueError as e:
        print(f"flashtap templates: {e}", file=sys.stderr)
        return 2
    finally:
        eng.dispose()
    if out is None:
        if args.json:
            print(report.model_dump_json(indent=2))
        else:
            print(f"{template_id}: verification failed ({len(report.issues)} issue(s))")
            for iss in report.issues:
                print(f"  [{iss.severity}] {iss.code} {iss.path}: {iss.message}")
        return 1
    if args.json:
        print(out.model_dump_json(indent=2))
    else:
        print(f"saved {out.version.template_id}@{out.version.version} ({out.version.content_hash[:12]})")
        for iss in report.issues:
            print(f"  [{iss.severity}] {iss.code} {iss.path}: {iss.message}")
    return 0


def cmd_templates_record_review(args: argparse.Namespace) -> int:
    """Save `strata-agent round-review --json` results on the versions they reviewed."""
    from flashtap.learners import db as learner_db
    from flashtap.templates import reviews

    _utf8()
    eng = learner_db.open_engine()
    try:
        for review in reviews.parse_reviews(Path(args.file).read_text(encoding="utf-8")):
            print(
                f"{review['kind']}: {reviews.record_review(eng, review, solver_model=args.solver_model, kits=Path(args.kits))}"
            )
    except (OSError, ValueError, KeyError) as e:
        print(f"flashtap templates: {e}", file=sys.stderr)
        return 2
    finally:
        eng.dispose()
    return 0


def cmd_templates_export(args: argparse.Namespace) -> int:
    import json

    from flashtap import voice
    from flashtap.learners import db as learner_db
    from flashtap.templates import export_release_bundle

    eng = learner_db.open_engine()
    try:
        bundle_out = export_release_bundle(
            eng,
            release_id=args.release_id,
            voice_store=voice.Store(voice.home()),
            include_drafts=args.include_drafts,
        )
    finally:
        eng.dispose()
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(bundle_out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    scope = "template(s) (including drafts)" if args.include_drafts else "live template(s)"
    ov_count = len(bundle_out.get("overlays", ()))
    ov_note = f" and {ov_count} overlay(s)" if ov_count else ""
    print(f"exported {len(bundle_out['templates'])} {scope}{ov_note} to {out_path}")
    return 0


def cmd_templates_import(args: argparse.Namespace) -> int:
    import json

    from flashtap import voice
    from flashtap.learners import db as learner_db
    from flashtap.templates import import_release_bundle

    data = json.loads(Path(args.bundle).read_text(encoding="utf-8"))
    eng = learner_db.open_engine()
    try:
        counts = import_release_bundle(
            eng,
            data,
            voice_store=None if args.skip_voice_check else voice.Store(voice.home()),
            seeds=args.seeds,
            publish=not args.no_publish,
        )
    finally:
        eng.dispose()
    failed_overlays = counts.get("overlays_failed", [])
    if not args.json and counts.get("retired"):
        print(f"left out, no longer played: {', '.join(counts['retired'])}")
    if args.json:
        print(json.dumps(counts, indent=2, sort_keys=True))
    else:
        ov_part = (
            f", overlays {counts.get('overlays', 0)} (published {counts.get('overlays_published', 0)}, "
            f"staged {counts.get('overlays_staged', 0)}, skipped {counts.get('overlays_skipped', 0)})"
            if any(counts.get(k, 0) for k in ("overlays", "overlays_published", "overlays_staged", "overlays_skipped"))
            else ""
        )
        print(
            f"imported {counts['templates']} template(s), published {counts['published']}, "
            f"staged {counts['staged']}, skipped {counts['skipped']}, snapshots {counts['snapshots']}{ov_part}"
        )
        if counts["failed"]:
            print("failed publish verification: " + ", ".join(counts["failed"]))
        if failed_overlays:
            print("failed overlays: " + ", ".join(failed_overlays))
    return 1 if (counts["failed"] or failed_overlays) else 0


def cmd_templates_copy_overlays(args: argparse.Namespace) -> int:
    from strata_python.db import local_url

    from flashtap.learners import db as learner_db
    from flashtap.templates import copy_overlays

    source = learner_db.open_engine()
    # Always the SQLite file of the folder named, never a configured database: this must not write to a shared one.
    target = learner_db.open_engine(local_url(args.home, "learners"))
    try:
        copied = copy_overlays(source, target)
    except ValueError as e:
        print(f"flashtap templates: {e}", file=sys.stderr)
        return 1
    finally:
        source.dispose()
        target.dispose()
    print(f"copied {copied} overlay version(s) to {args.home}")
    return 0


def cmd_taxonomy_missing(args: argparse.Namespace) -> int:
    """The key concepts with no picture. Exit 1 only when it cannot ask: gaps are a report."""
    from strata_python.clients.taxonomy import Rejected, TaxonomyClient, Unavailable

    from flashtap import concepts

    _utf8()
    client = TaxonomyClient(app="flashtap")
    try:
        r = concepts.missing(client, group=args.group, level=args.level)
    except (Rejected, Unavailable) as e:
        print(f"flashtap taxonomy: strata-taxonomy at {client.url()} did not answer: {e}", file=sys.stderr)
        return 1
    except ValueError as e:
        print(f"flashtap taxonomy: {e}", file=sys.stderr)
        return 1
    if args.json:
        print(r.model_dump_json(indent=1))
        return 0
    print(f"{len(r.missing)} of the {r.wanted} on {r.word_list} have no picture.")
    for t in r.levels:
        print(f"  level {t.level}: {t.covered}/{t.total} covered")
    groups: dict[str, list[str]] = {}
    for m in r.missing:
        groups.setdefault(m.group or "other", []).append(m.word)
    for group, words in groups.items():
        print(f"  {group} ({len(words)}): {', '.join(words)}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="flashtap")
    sub = p.add_subparsers(dest="cmd", required=True)
    shared.add_doctor(sub, "flashtap", __version__, ("fastapi", "uvicorn", "pydantic", "strata_python"))
    r = sub.add_parser("round", help="print one round (the same seed prints the same round)")
    r.add_argument("--mode", choices=[m.value for m in rounds.Mode])
    r.add_argument("--choices", type=int, choices=range(rounds.MIN_CHOICES, rounds.MAX_CHOICES + 1))
    r.add_argument("--seed", type=int)
    r.add_argument("--version", type=int, help="the template version to rebuild (only the current one is kept)")
    r.add_argument("--json", action="store_true")
    r.set_defaults(fn=cmd_round)
    c = sub.add_parser("content", help="check or list the content packs")
    csub = c.add_subparsers(dest="content_cmd", required=True)
    ck = csub.add_parser("check", help="find dangling edges, cycles, unmapped objectives and other pack errors")
    ck.add_argument("--packs", help="a folder of *.toml packs to check instead of the packaged ones")
    ck.set_defaults(fn=cmd_content_check)
    ls = csub.add_parser("list", help="print the skills by domain and strand")
    ls.add_argument("--json", action="store_true", help="the API's shape (GET /api/content)")
    ls.set_defaults(fn=cmd_content_list)
    sy = csub.add_parser(
        "sync", help="keep what Flashtap plays of a learning-research export and write it over the committed bundle"
    )
    sy.add_argument("source", help="the file `export_bundle.py --out` wrote")
    sy.add_argument("--to", help="write here instead of the packaged bundle (for tests)")
    sy.set_defaults(fn=cmd_content_sync)
    cv = csub.add_parser("coverage", help="count the research graph's skills that have a round, by subject and band")
    cv.add_argument("--subject", action="append", help="only this subject (english, maths, ...); may be repeated")
    cv.add_argument("--band", action="append", help="only bands starting with this (L0, L1.2, ...); may be repeated")
    cv.add_argument("--missing", action="store_true", help="also name each skill that could have a round and has none")
    cv.add_argument("--json", action="store_true")
    cv.set_defaults(fn=cmd_content_coverage)
    ad = csub.add_parser("adopted", help="skills whose live round was played with nobody stuck, for learning-research")
    ad.set_defaults(fn=cmd_content_adopted)
    lr = sub.add_parser("learners", help="read the learner records")
    lsub = lr.add_subparsers(dest="learners_cmd", required=True)
    ll = lsub.add_parser("list", help="each learner with the rounds recorded")
    ll.set_defaults(fn=cmd_learners_list)
    rb = lsub.add_parser("rebuild", help="rebuild an export's estimates from its events and compare")
    rb.add_argument("export", help="a file from the Learner screen's Export (GET /api/learners/{id}/export)")
    rb.add_argument("--current-packs", action="store_true", help="report on today's skills, not the export's")
    rb.set_defaults(fn=cmd_learners_rebuild)
    rd = sub.add_parser("rounds", help="the rounds made ahead for each learner (docs/night-job.md)")
    rdsub = rd.add_subparsers(dest="rounds_cmd", required=True)
    rm = rdsub.add_parser("make", help="make the next set now; exit 1 if a learner's set failed")
    rm.add_argument("--learner", help="a nickname or id; without it, every learner who is due a set")
    rm.set_defaults(fn=cmd_rounds_make)
    rr = rdsub.add_parser(
        "rebuild",
        help="withdraw: take templates out of the set in play; quick: make again what changed; full: the night job",
    )
    rr.add_argument("size", choices=("withdraw", "quick", "full"))
    rr.add_argument(
        "--template",
        action="append",
        help="a kind or template id, repeatable: needed by withdraw; quick without it checks every unplayed round",
    )
    rr.add_argument("--learner", help="a nickname or id; without it, every learner (full: every learner who is due)")
    rr.set_defaults(fn=cmd_rounds_make)
    ru = rdsub.add_parser("due", help="the made rounds waiting for a review, by template")
    ru.add_argument("--json", action="store_true", help="as JSON, for strata-agent's round review")
    ru.set_defaults(fn=cmd_rounds_due)
    rv = rdsub.add_parser("reviewed", help="take in reviews of made rounds from a JSON file")
    rv.add_argument("file", help="a JSON list of reviews (engine/madereview.py `Review`)")
    rv.set_defaults(fn=cmd_rounds_reviewed)
    rx = rdsub.add_parser("withdrawn", help="the made rounds a review withdrew in the last three days, and why")
    rx.add_argument("--json", action="store_true")
    rx.set_defaults(fn=cmd_rounds_withdrawn)
    rs = rdsub.add_parser("restore", help="put rounds a review withdrew back: a person looked and they are fine")
    rs.add_argument("made", nargs="+", help="an id `rounds withdrawn` prints")
    rs.set_defaults(fn=cmd_rounds_restore)
    rp = rdsub.add_parser("report", help="the weekly report: the night job's counts and how the picker's guesses held")
    rp.add_argument("--days", type=int, default=7, help="how many days back from now (default 7)")
    rp.add_argument("--json", action="store_true")
    rp.set_defaults(fn=cmd_rounds_report)
    rw = rdsub.add_parser("watch", help="the templates on watch and their answers so far")
    rw.add_argument("--settle", action="store_true", help="first make live or pull those whose answers say so")
    rw.set_defaults(fn=cmd_rounds_watch)
    rn = rdsub.add_parser("not-this", help="withdraw a template's unplayed rounds; pull it if it is on watch")
    rn.add_argument("template")
    rn.add_argument("--note", help="why, for whoever repairs it")
    rn.set_defaults(fn=cmd_rounds_not_this)
    rl = rdsub.add_parser("made", help="each learner's set in play and what is left of it")
    rl.set_defaults(fn=cmd_rounds_made)
    en = sub.add_parser("engine", help="the adaptive engine")
    esub = en.add_subparsers(dest="engine_cmd", required=True)
    sm = esub.add_parser(
        "simulate", help="simulated learners: held-out log loss of each model, skills learnt per policy"
    )
    sm.add_argument("--learners", type=int, default=200, help="how many (at least 4; 30%% are held out)")
    sm.add_argument("--sessions", type=int, default=6, help="sessions each, one to three days apart")
    sm.add_argument("--seed", type=int, default=1)
    sm.add_argument("--json", action="store_true")
    sm.set_defaults(fn=cmd_engine_simulate)
    cp = esub.add_parser("compare", help="simulated learners who can say no: ways of choosing the next round")
    cp.add_argument("--learners", type=_positive, default=60)
    cp.add_argument("--sessions", type=_positive, default=8)
    cp.add_argument("--seeds", type=_positive, default=1, help="runs of each, with seeds 1 up")
    names = ["engine", "uniform", "zpdes", "value", "value-myopic", "value-floor"]
    cp.add_argument("--picker", action="append", choices=names, help="only this one (repeatable)")
    settings_ = ["restores", "nothing", "bores", "misspecified"]
    cp.add_argument("--setting", action="append", choices=settings_, help="only this one (repeatable)")
    cp.add_argument("--json", action="store_true")
    cp.set_defaults(fn=cmd_engine_compare)
    ef = esub.add_parser("fit", help="fit the learned weights from the learner records and check them offline")
    ef.add_argument("--horizon", type=int, default=10, help="answers after a round its progress is measured over")
    ef.add_argument("--strength", type=float, default=200.0, help="decisions' worth the hand-set weights count as")
    ef.add_argument("--write", action="store_true", help="save it, for new sessions to take if its check passed")
    ef.add_argument("--json", action="store_true")
    ef.set_defaults(fn=cmd_engine_fit)
    sl = esub.add_parser("learn", help="simulated learners: fit the learned weights, check them, play them off")
    sl.add_argument("--learners", type=int, default=200, help="in the group fitted from, and in the fresh group")
    sl.add_argument("--sessions", type=int, default=6)
    sl.add_argument("--seed", type=int, default=1)
    sl.add_argument("--horizon", type=int, default=10, help="answers after a round its progress is measured over")
    sl.add_argument("--truth", action="store_true", help="fit to the skills truly learnt, not the engine's estimate")
    sl.add_argument("--strength", type=float, default=200.0)
    sl.add_argument("--json", action="store_true")
    sl.set_defaults(fn=cmd_engine_simulate_learned)
    pl = sub.add_parser("player", help="the Flashtap player's records (docs/player.md)")
    psub = pl.add_subparsers(dest="player_cmd", required=True)
    pi = psub.add_parser("import", help="log a player activity file's answers and moves (a file twice lands once)")
    pi.add_argument("activity", help="a flashtap-player-activity@1 JSON file, as the player's sync hands it over")
    pi.add_argument(
        "--json", action="store_true", help="the report as JSON: the ids taken, refused and judged otherwise"
    )
    pi.set_defaults(fn=cmd_player_import)
    pj = psub.add_parser("journey", help="make a learner's next journey; exit 1 if a line it says has no clip")
    pj.add_argument("learner", help="the learner's id (flashtap learners list)")
    pj.add_argument("--out", help="write the journey (flashtap-journey@1 JSON) here")
    pj.add_argument("--per-step", type=int, default=6, help="rounds made at each step (default %(default)s)")
    pj.set_defaults(fn=cmd_player_journey)
    ps = psub.add_parser("sync", help="pull the player's answers in; --full also pushes learners, clips and journeys")
    ps.add_argument("--full", action="store_true", help="after the pull, plan and push every learner's next journey")
    ps.add_argument("--json", action="store_true")
    ps.set_defaults(fn=cmd_player_sync)
    pc = psub.add_parser("clear-password", help="let a learner's name be claimed again on the player")
    pc.add_argument("nickname", help="the learner's nickname (flashtap learners list)")
    pc.set_defaults(fn=cmd_player_clear_password)
    pr = psub.add_parser("rehearse", help="simulated learners playing their journeys through the step rule")
    pr.add_argument("--learners", type=int, default=30)
    pr.add_argument("--sessions", type=int, default=2, help="sessions on Flashtap before the journey is made")
    pr.add_argument("--rounds", type=int, default=60, help="rounds of the journey each plays")
    pr.add_argument("--seed", type=int, default=1)
    pr.add_argument("--up-after", type=int, default=None, help="one rule for all: right in a row to step up")
    pr.add_argument("--down-after", type=int, default=1, help="with --up-after: missed in a row to step down")
    pr.add_argument("--json", action="store_true")
    pr.set_defaults(fn=cmd_player_rehearse)
    vo = sub.add_parser("voice", help="the recorded voice: what Flashtap says, and its clips")
    vsub = vo.add_subparsers(dest="voice_cmd", required=True)
    vl = vsub.add_parser("lines", help="every line Flashtap says, with its clip's source or 'missing'")
    vl.add_argument("--missing", action="store_true", help="only the lines with no clip")
    vl.set_defaults(fn=cmd_voice_lines)
    vs = vsub.add_parser("status", help="how many lines have clips, and the sounds not made yet")
    vs.set_defaults(fn=cmd_voice_status)
    vb = vsub.add_parser("build", help="make the missing clips with strata-models (role speak)")
    vb.add_argument(
        "--voice", default=voice_default(), help="the Kokoro voice (default %(default)s; UK voices start b)"
    )
    vb.add_argument("--model", default=None, help="a strata-models model other than the speak role's")
    vb.add_argument("--force", action="store_true", help="remake made clips (never a recording)")
    vb.add_argument("--only", choices=("sounds", "sentences"), default=None)
    vb.add_argument("--limit", type=int, default=0, help="at most this many lines (a first listen)")
    vb.set_defaults(fn=cmd_voice_build)
    vn = vsub.add_parser(
        "sounds", help="fetch the recording of every phonics sound that has none (what the server does at start)"
    )
    vn.add_argument("--missing", action="store_true", help="only list the sounds with no recording")
    vn.set_defaults(fn=cmd_voice_sounds)
    tk = sub.add_parser("talk", help="the varied lines around a round, written by strata-models (role write)")
    tsub = tk.add_subparsers(dest="talk_cmd", required=True)
    tw = tsub.add_parser("write", help="fill each moment's pool of lines (what the server does at start)")
    tw.add_argument("moment", nargs="*", help="only these moments (right, retry, intro.counting, ...)")
    tw.set_defaults(fn=cmd_talk_write)
    tl = tsub.add_parser("list", help="each moment's fixed line and written lines")
    tl.add_argument("moment", nargs="*", help="only these moments")
    tl.set_defaults(fn=cmd_talk_list)
    ts = tsub.add_parser("strike", help="never say a written line again")
    ts.add_argument("line", help="the line as written, with {name} where the nickname goes")
    ts.set_defaults(fn=cmd_talk_strike)
    ly = sub.add_parser("lessons", help="lessons: keep what `strata-agent lesson` wrote in the lessons pack")
    lsub = ly.add_subparsers(dest="lessons_cmd", required=True)
    li = lsub.add_parser("import", help="keep lesson JSON files or folders in packs/lessons-heard.toml")
    li.add_argument("lessons", nargs="+")
    li.add_argument("--specs", default="", help="the folder of specs they were written from (skill titles)")
    li.add_argument("--out", default="", help="the pack file (default: the packaged one)")
    li.set_defaults(fn=cmd_lessons_import)
    pi = sub.add_parser("pictures", help="what is known of the pictures the words are drawn with")
    pisub = pi.add_subparsers(dest="pictures_cmd", required=True)
    pc = pisub.add_parser("colours", help="copy the colours strata-etch records into the package")
    pc.add_argument("--etch", help="strata-etch's address (default: FLASHTAP_ETCH_URL)")
    pc.set_defaults(fn=cmd_pictures_colours)
    sy = sub.add_parser("stories", help="stories: write one with strata-models, list, show and choose a candidate")
    ssub = sy.add_subparsers(dest="stories_cmd", required=True)
    sw = ssub.add_parser(
        "write", help="write a story from a spec file and up to N judged edits, keeping every candidate"
    )
    sw.add_argument("id")
    sw.add_argument("spec", help="the story's spec (JSON)")
    sw.add_argument("--band", default="", help="the pathway band it is for")
    sw.add_argument("-n", type=int, default=3, help="edit rounds")
    sw.set_defaults(fn=cmd_stories_write)
    sp = ssub.add_parser("pictures", help="copy the approved story pictures from strata-etch into the package")
    sp.add_argument("--etch", help="strata-etch's address (default: FLASHTAP_ETCH_URL)")
    sp.set_defaults(fn=cmd_stories_pictures)
    sd = ssub.add_parser("describe", help="read a story's structure with strata-models and keep the reading")
    sd.add_argument("id")
    sd.add_argument("candidate", nargs="?", type=int, default=None, help="a candidate id (default: the one in use)")
    sd.set_defaults(fn=cmd_stories_describe)
    si = ssub.add_parser(
        "import", help="keep research story packs (JSON files or folders) as stories, scored by code only"
    )
    si.add_argument("packs", nargs="+")
    si.add_argument(
        "--band", default="", help="the pathway band (default: none; a pack's reading level is not a pathway band)"
    )
    si.set_defaults(fn=cmd_stories_import)
    se = ssub.add_parser(
        "export", help="keep the approved stories (or the ones named) in packs/stories-heard.toml for rounds to use"
    )
    se.add_argument("ids", nargs="*", help="story ids to export whatever their status (default: every approved story)")
    se.add_argument("--status", default="approved")
    se.add_argument("--out", help="the pack file to write (default: the packs folder)")
    se.set_defaults(fn=cmd_stories_export)
    sl = ssub.add_parser("list", help="the stories and how they stand")
    sl.add_argument("--status")
    sl.add_argument("--band")
    sl.set_defaults(fn=cmd_stories_list)
    ss = ssub.add_parser("show", help="a story's candidates and their totals")
    ss.add_argument("id")
    ss.set_defaults(fn=cmd_stories_show)
    sc = ssub.add_parser("choose", help="choose a candidate (a person's pick beats the best score)")
    sc.add_argument("id")
    sc.add_argument("candidate", type=int, nargs="?")
    sc.add_argument("--clear", action="store_true")
    sc.set_defaults(fn=cmd_stories_choose)
    kd = sub.add_parser("kinds", help="which kinds of round are draft and which are live")
    ksub = kd.add_subparsers(dest="kinds_cmd", required=True)
    ks = ksub.add_parser("status", help="every kind, draft or live, with its right answers")
    ks.add_argument("--only", choices=["draft", "live"])
    ks.set_defaults(fn=cmd_kinds_status)
    for name, status in (("publish", "live"), ("draft", "draft")):
        kp = ksub.add_parser(
            name, help=f"make these kinds {status}" + (" (the engine may choose them)" if status == "live" else "")
        )
        kp.add_argument("modes", nargs="+")
        kp.add_argument("--note", default="")
        kp.set_defaults(fn=cmd_kinds_set, status=status)
    kk = ksub.add_parser("kit", help="write a review kit (kind, curriculum, sample rounds, clips) for each kind")
    kk.add_argument("modes", nargs="*", help="kind values, or `all`")
    kk.add_argument("--template", help="a DB template ref (<id>@<version> or <id>)")
    kk.add_argument("--template-file", help="a RoundTemplate JSON file to kit without a Mode entry")
    kk.add_argument("--out", required=True, help="folder to write <kind>/kit.json into")
    kk.add_argument("--seeds", type=_seeds, default=3, help="rounds per step (1 to 8)")
    kk.add_argument(
        "--rounds",
        type=_exact_rounds,
        help="with --template or --template-file: these very rounds in place of a sample, as step:seed, comma separated",
    )
    kk.set_defaults(fn=cmd_kinds_kit)
    km = ksub.add_parser("mark", help="mark an answer to a round of a review kit with its generator's check")
    km.add_argument("kit", help="the kit folder (holding kit.json)")
    km.add_argument("round", help="a round id of the kit")
    km.add_argument("response", help="the answer as a JSON object")
    km.set_defaults(fn=cmd_kinds_mark)
    kx = ksub.add_parser(
        "sources", help="write the material a template author may read for a kind (its dossier, its words)"
    )
    kx.add_argument("mode", nargs="?", default="", help="a kind value or DB template id")
    kx.add_argument("--template-file", help="a RoundTemplate JSON file to build sources from")
    kx.add_argument(
        "--skill", action="append", default=[], help="a curriculum skill id, for a new template; repeatable"
    )
    kx.add_argument("--out", required=True, help="folder to write sources.json into")
    kx.set_defaults(fn=cmd_kinds_sources)
    kseed = ksub.add_parser(
        "seed", help="every kind a draft except those with enough right answers (replaces every row)"
    )
    kseed.add_argument("--min-right", type=int, default=5)
    kseed.set_defaults(fn=cmd_kinds_seed)
    tp = sub.add_parser("templates", help="DB-backed round templates, verification, and release bundles")
    tpsub = tp.add_subparsers(dest="templates_cmd", required=True)
    tc = tpsub.add_parser("capabilities", help="print registered generators, schemas, and input sources")
    tc.add_argument("--json", action="store_true")
    tc.set_defaults(fn=cmd_templates_capabilities)
    tv = tpsub.add_parser("verify", help="verify a RoundTemplate JSON file across all six verification layers")
    tv.add_argument("--file", required=True, help="path to a RoundTemplate JSON file")
    tv.add_argument("--mode", choices=("draft", "publish"), default="draft")
    tv.add_argument("--seeds", type=_positive, default=None)
    tv.add_argument("--json", action="store_true")
    tv.set_defaults(fn=cmd_templates_verify)
    ta = tpsub.add_parser("assets", help="list the pictures, diagrams and scenes templates are waiting for")
    ta.add_argument("--template", help="only this template")
    ta.add_argument("--request", action="store_true", help="ask strata-etch for the ones not yet asked for")
    ta.add_argument("--etch", help="strata-etch's address (default: FLASHTAP_ETCH_URL)")
    ta.set_defaults(fn=cmd_templates_assets)
    tsave = tpsub.add_parser("save", help="verify a RoundTemplate JSON file and save a new draft revision")
    tsave.add_argument("--file", required=True, help="path to a RoundTemplate JSON file")
    tsave.add_argument("--author", choices=("human", "strata-agent", "migration"), default="strata-agent")
    tsave.add_argument("--author-run-id", default=None)
    tsave.add_argument("--note", default=None)
    tsave.add_argument("--seeds", type=_positive, default=None)
    tsave.add_argument("--json", action="store_true")
    tsave.set_defaults(fn=cmd_templates_save)
    trv = tpsub.add_parser("record-review", help="save round review results on the versions they reviewed")
    trv.add_argument("file", help="the output of `strata-agent round-review --json`")
    trv.add_argument("--solver-model", required=True, help="the model that solved the rounds in that run")
    trv.add_argument("--kits", required=True, help="the folder of review kits that run read, with their render reports")
    trv.set_defaults(fn=cmd_templates_record_review)
    tex = tpsub.add_parser("export", help="export templates and snapshots as a portable D1/R2 bundle")
    tex.add_argument("--out", required=True, help="output JSON path")
    tex.add_argument("--release-id", default=None)
    tex.add_argument(
        "--include-drafts",
        action="store_true",
        help="include draft and reviewed templates and overlays with status metadata",
    )
    tex.set_defaults(fn=cmd_templates_export)
    tim = tpsub.add_parser("import", help="import a portable release bundle into the database")
    tim.add_argument("bundle", help="input JSON bundle path")
    tim.add_argument(
        "--seeds", type=_positive, default=None, help="seeds per step for destination publish verification"
    )
    tim.add_argument("--no-publish", action="store_true", help="stage imported versions without promoting live")
    tim.add_argument(
        "--skip-voice-check",
        action="store_true",
        help="skip voice-manifest clip verification when bootstrapping a DB without local audio clips",
    )
    tim.add_argument("--json", action="store_true")
    tim.set_defaults(fn=cmd_templates_import)
    tco = tpsub.add_parser(
        "copy-overlays", help="copy the stories and lessons, version numbers kept, into another home's empty database"
    )
    tco.add_argument("home", help="the other FLASHTAP_HOME folder")
    tco.set_defaults(fn=cmd_templates_copy_overlays)
    wd = sub.add_parser("words", help="the picture words")
    wsub = wd.add_subparsers(dest="words_cmd", required=True)
    ws = wsub.add_parser(
        "sentences", help="write sentences that use each word, into packs/sentences.toml (strata-models, role write)"
    )
    ws.add_argument("word", nargs="*", help="only these word ids")
    ws.add_argument("--per", type=int, default=sentences_per_word(), help="sentences to have for each word")
    ws.set_defaults(fn=cmd_words_sentences)
    tx = sub.add_parser("taxonomy", help="check Flashtap against strata-taxonomy's lists")
    txsub = tx.add_subparsers(dest="taxonomy_cmd", required=True)
    tm = txsub.add_parser("missing", help="what a picture library should show and Flashtap cannot (reads only)")
    tm.add_argument("--group", default="", help="only one group, such as body or home")
    tm.add_argument(
        "--level", type=int, default=0, choices=(1, 2, 3), help="only words this common: 1 is the commonest"
    )
    tm.add_argument("--json", action="store_true")
    tm.set_defaults(fn=cmd_taxonomy_missing)
    shared.add_openapi(sub, _create_app)  # web/openapi.json, from the repository root; --check in CI
    shared.add_set(sub, settings.SETTINGS)
    shared.add_serve(sub, run_server, default_port=PORT)
    a = p.parse_args(argv)
    return a.fn(a)
