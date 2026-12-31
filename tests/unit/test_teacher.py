"""The teacher's pages' data (engine/outline.py, engine/appraisal.py): the pathway as the engine has it, learners laid
over it, and one learner's recent activity and appraisal, over HTTP on a real migrated database. Learners are invented."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from strata_python.db.web import database

from flashtap import rounds
from flashtap.engine import appraisal, model, outline, pathway, policy
from flashtap.learners.estimators import Estimate
from flashtap.learners.evidence import Told
from flashtap.learners.fluency import Fluency
from flashtap.learners.misconceptions import MisconceptionReport, MisconceptionStatus
from flashtap.learners.report import SkillReport, State
from flashtap.learners.transfer import Transfer
from flashtap.mechanics import Mode
from flashtap.server.app import create_app

G = model.graph()
COUNT = "maths.counting.objects"


@pytest.fixture
def client():
    app = create_app()
    yield TestClient(app)
    database(app).close()


def test_the_outline_is_the_pathway_the_engine_follows():
    o = outline.outline(model.graph(), {})
    assert [b.title for b in o.bands] == [t for t, _ in pathway.BANDS]
    assert [s.mode for b in o.bands for s in b.stops] == [m for _, ms in pathway.BANDS for m in ms]
    assert o.bands[0].opens == "From the start"
    assert o.bands[1].opens == f"Opens once 67% of “{pathway.BANDS[0][0]}” is shown"
    stops = {s.mode: s for b in o.bands for s in b.stops}
    counting = stops[Mode.COUNTING]
    assert [n.skill for n in counting.needs] == sorted(n.skill for n in counting.needs)  # a stable order
    assert counting.steps[0].level == 0
    assert counting.steps[0].says
    assert counting.check is not None
    assert counting.check_name == rounds.MODE_NAMES[counting.check][0]
    assert stops[Mode.SAME_PICTURE].needs == []
    for s in stops.values():  # every need is a kind on the pathway, not a held-out one
        assert all(n.mode in stops for n in s.needs)


def test_the_pathway_over_http(client):
    body = client.get("/api/v1/pathway").json()
    assert sum(len(b["stops"]) for b in body["bands"]) == sum(len(ms) for _, ms in pathway.BANDS)


def play(
    client: TestClient,
    learner: str,
    rights: list[bool],
    *,
    ago: timedelta = timedelta(hours=1),
    first: int = 0,
    taps: dict[str, object] | None = None,
) -> None:
    at = datetime.now(UTC) - ago
    for n, right in enumerate(rights, first):
        choices = rounds.TEMPLATES[Mode.COUNTING].levels[0].choices
        r = rounds.at_level(Mode.COUNTING, 0, n + 1)
        option = r.answer if right else next(o.id for o in r.options if not o.correct)
        shown = at + timedelta(minutes=n)
        body = {
            "event_id": f"{learner[:8]}{n:024d}",
            "learner_id": learner,
            "session_id": learner,
            "mode": "counting",
            "version": 1,
            "choices": choices,
            "seed": n + 1,
            "level": 0,
            "asked": "next",
            "presented_at": shown.isoformat(),
            "answered_at": (shown + timedelta(seconds=4)).isoformat(),
            "first_answer": {"option": option},
            "tries": 1 if right else 2,
            "outcome": "right",
            **({"taps": taps} if taps is not None else {}),
        }
        assert client.post("/api/attempts", json=body).status_code == 200


def test_a_learner_with_no_rounds_is_at_the_start(client):
    lid = client.post("/api/learners", json={"nickname": "Fox"}).json()["id"]
    a = client.get(f"/api/v1/learners/{lid}/appraisal").json()
    assert a["standing"]["band"] == 0
    assert a["standing"]["shown"] == 0
    assert a["standing"]["steady"] == "steady"
    assert a["recent"] == []
    assert a["days"] == []
    assert {i["tone"] for i in a["items"]} == {"next"}  # only the first steps are open
    placed = client.get("/api/v1/pathway/learners", params={"ids": [lid]}).json()["learners"]
    assert placed[0]["marks"] == []
    assert placed[0]["steps"] == {}
    assert placed[0]["standing"] == a["standing"]  # the Learners list and the learner's page never count differently
    assert placed[0]["looks"] == 0
    assert client.get("/api/v1/pathway/learners").json() == {"learners": []}


def test_the_appraisal_names_what_is_strong_and_what_is_not(client):
    owl = client.post("/api/learners", json={"nickname": "Owl"}).json()["id"]
    play(client, owl, [True] * 2, ago=timedelta(days=20), first=100)  # too long ago for the days summed
    play(client, owl, [True] * 8, ago=timedelta(hours=3))
    a = client.get(f"/api/v1/learners/{owl}/appraisal").json()
    by_tone = {i["tone"]: i for i in a["items"]}
    assert "strength" in by_tone
    assert "Right first time 10 of 10" in by_tone["strength"]["text"]
    assert a["standing"]["week"] == 8
    assert a["standing"]["recent_right"] == 10
    assert a["standing"]["recent_of"] == 10
    assert len(a["recent"]) == 10
    assert a["recent"][0]["right"] is True
    assert a["recent"][0]["name"] == "Counting"
    assert a["recent"][0]["at"] > a["recent"][-1]["at"]  # newest first
    assert sum(d["rounds"] for d in a["days"]) == 8
    assert sum(d["rushed"] for d in a["days"]) == 0  # boards that kept no taps say nothing of hurry

    fox = client.post("/api/learners", json={"nickname": "Fox"}).json()["id"]
    play(client, fox, [False] * 6, ago=timedelta(hours=2), taps={"shut": 4, "opened": 900})
    b = client.get(f"/api/v1/learners/{fox}/appraisal").json()
    # One sitting, tapped on a shut board throughout: counted once, on the day it began, even if it ran past midnight.
    assert min(b["days"], key=lambda d: d["date"])["rushed"] == 1
    assert sum(d["rushed"] for d in b["days"]) == 1
    assert any(i["tone"] == "gap" and "none counted yet" in i["text"] for i in b["items"])
    assert b["standing"]["steady"] == "struggling"

    both = client.get("/api/v1/pathway/learners", params={"ids": [owl, fox]}).json()["learners"]
    assert [p["nickname"] for p in both] == ["Owl", "Fox"]
    counting = {m["skill"]: m for m in both[0]["marks"]}["maths.counting.objects"]
    assert counting["state"] == "independent"
    assert counting["shown"] is True
    assert both[0]["steps"]["counting"] >= 0
    assert both[0]["standing"]["band_title"] == "First steps"
    assert both[0]["looks"] == 0
    assert both[1]["standing"]["steady"] == "struggling"
    assert both[1]["looks"] == sum(i["tone"] in ("gap", "watch") for i in b["items"]) >= 1


def test_the_longest_tile_id_the_board_sends_goes_through_the_api(client):
    hen = client.post("/api/learners", json={"nickname": "Hen"}).json()["id"]
    # 256 characters as the server counts them, the last outside the basic plane (two code units in a browser).
    play(client, hen, [True], taps={"taps": [{"at": 5, "tile": "x" * 255 + "\U0001f600"}]})
    assert client.get(f"/api/v1/learners/{hen}/appraisal").json()["standing"]["week"] == 1


def test_what_is_open_to_a_learner_is_listed_next(client):
    lid = client.post("/api/learners", json={"nickname": "Owl"}).json()["id"]
    play(client, lid, [True] * 4)
    a = client.get(f"/api/v1/learners/{lid}/appraisal").json()
    assert all(i["mode"] for i in a["items"] if i["tone"] == "next")
    assert not {i["mode"] for i in a["items"]} & {
        m.value for m in rounds.DISABLED
    }  # a kind no story can build is not open
    assert len({i["skill"] for i in a["items"] if i["tone"] == "next"}) <= 5
    assert not {i["skill"] for i in a["items"] if i["tone"] == "next"} & policy.TAUGHT.intersection(
        {
            p["skill"]
            for p in client.get("/api/v1/pathway/learners", params={"ids": [lid]}).json()["learners"][0]["marks"]
            if p["shown"]
        }
    )


def test_an_unknown_learner_is_refused(client):
    assert client.get("/api/v1/learners/nope/appraisal").status_code == 404


def report(
    skill: str, state: State, *, counted: int = 6, right: int = 5, p: float = 0.9, **more: object
) -> SkillReport:
    return SkillReport(
        skill=skill,
        title=skill,
        domain="Maths",
        strand="Counting",
        state=state,
        estimates=[Estimate(model="bkt@2", p=p, used=counted)],
        counted=counted,
        right=right,
        held=0,
        mechanics=[],
        last_seen=None,
        **more,  # pyright: ignore[reportArgumentType]
    )


def test_each_kind_of_line_is_worded_for_the_evidence_that_makes_it():
    mixup = MisconceptionReport(
        id="m",
        title="Confuses 6 and 9",
        signs="Taps 9 for 6.",
        probe="Show 6 beside 9.",
        checks=True,
        skills=[COUNT],
        status=MisconceptionStatus.SUSPECTED,
        offered=6,
        wrong=4,
        shown=4,
        expected=0.5,
        last_shown=None,
    )
    quiet = mixup.model_copy(update={"status": MisconceptionStatus.CLEARED})
    free = mixup.model_copy(update={"skills": []})
    reports = [
        report(COUNT, State.EMERGING, right=1, p=0.2, suspected=["Confuses 6 and 9"]),
        report(
            "maths.cardinality.give_n",
            State.INDEPENDENT,
            fluency=Fluency(seconds=3.0, low=2.0, high=5.0, used=5, trend="slower"),
            transfer=Transfer(mode=Mode.WHICH_GROUP, name="Which group", tried=3, right=1, passed=False),
        ),
    ]
    told = Told(id="1" * 32, skill="language.matching.picture", says="can", observer="parent", at=datetime.now(UTC))
    found = appraisal.items(model.fold([], G, told=[told]), reports, [mixup, quiet, free], {})
    by_tone = {t: [i for i in found if i.tone == t] for t in appraisal.Tone}
    assert "held at emerging by a suspected mix-up (Confuses 6 and 9)" in by_tone[appraisal.Tone.WORKING][0].text
    assert [i.title for i in by_tone[appraisal.Tone.GAP]] == [
        "Confuses 6 and 9",
        "Confuses 6 and 9",
        COUNT,
    ]  # a mix-up with no skill still shows
    assert "Missing most: right first time 1 of 6" in by_tone[appraisal.Tone.GAP][2].text
    assert "typically 3.0 s" in by_tone[appraisal.Tone.STRENGTH][0].text
    watch = " ".join(i.text for i in by_tone[appraisal.Tone.WATCH])
    assert "Getting slower" in watch
    assert "not yet in its second form (Which group: 1 of 3)" in watch
    # The link goes to a kind the Pathway page can open, never to the transfer kind (held out of practice).
    assert all(i.mode is None or i.mode in {m.value for _, ms in pathway.BANDS for m in ms} for i in found)


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes([Mode.COUNTING, Mode.SAME_PICTURE, Mode.WHICH_GROUP])
    ):
        yield
