from datetime import date

from app.eligibility import check, experience_years, graduation_year, read_rules
from app.quotes import claim_ok, quote_in
from app.schemas import Candidate, Job
from app.scoring import score
from app.skills import candidate_skills, find_skills, job_skills

TODAY = date(2026, 12, 4)


# --- skills ---------------------------------------------------------------

def test_spelling_variants_map_to_one_skill():
    assert set(find_skills("ReactJS, react.js and React")) == {"React"}
    assert "PostgreSQL" in find_skills("postgres")


def test_implied_skills():
    have = candidate_skills("Built a Next.js frontend and a FastAPI backend.")
    assert {"React", "JavaScript", "REST APIs", "Full-stack development"} <= have


def test_go_only_matches_the_language():
    assert "Go" not in find_skills("Ready to go to market fast")
    assert "Go" in find_skills("Java, Python, C++, or Go")


def test_or_list_becomes_one_of_group():
    singles, groups = job_skills("Applying Java, JavaScript, Python, C++, or Go, and REST APIs.")
    assert frozenset({"Java", "JavaScript", "Python", "C++", "Go"}) in [g for g, _ in groups]
    assert "REST APIs" in singles and "Java" not in singles


def test_good_to_have_section(job):
    singles, groups = job_skills(job.description)
    assert singles["FastAPI"] == "required"
    assert singles["Docker"] == "nice_to_have"
    assert (frozenset({"Kafka", "RabbitMQ"}), "nice_to_have") in groups


# --- eligibility -------------------------------------------------------------

def test_reads_batch_cgpa_backlogs(job):
    rules = read_rules(job)
    assert rules.batch_years == [2026, 2027]
    assert rules.cgpa_cutoff == 7.5
    assert rules.no_backlogs_required
    assert rules.experience_range == (0.0, 1.0)


def test_wrong_batch_is_a_blocker(job, resume):
    e = check(job, resume, Candidate(graduation_year=2028), TODAY)
    assert e.batch_ok is False and e.blockers


def test_low_cgpa_is_a_blocker_unknown_cgpa_is_not(job, resume):
    assert check(job, resume, Candidate(cgpa=6.9), TODAY).blockers
    e = check(job, resume, Candidate(), TODAY)
    assert e.cgpa_ok is None and not e.blockers


def test_internships_count_half_and_club_roles_dont_count(resume):
    assert graduation_year(resume) == 2027
    # 6 months + 3 months of internships = 9 months at half weight; the club presidency is ignored
    assert experience_years(resume, TODAY) == 0.4


def test_salesforce_style_line():
    rules = read_rules(Job(title="x", description="They'll screen for:\n- 2027 CS-related graduation\n- 7 CGPA and no backlogs"))
    assert rules.batch_years == [2027] and rules.cgpa_cutoff == 7.0 and rules.no_backlogs_required


# --- score -------------------------------------------------------------------

def test_score_is_deterministic(job, resume):
    have = candidate_skills(resume)
    singles, groups = job_skills(job.description)
    e = check(job, resume, Candidate(), TODAY)
    assert score(singles, groups, have, e) == score(singles, groups, have, e)
    total, verdict, matched, missing = score(singles, groups, have, e)
    assert verdict == "strong" and "FastAPI" in matched
    assert any(m.skill == "One of: Kafka, RabbitMQ" for m in missing)


# --- quote check ----------------------------------------------------------------

def test_exact_and_lightly_formatted_quotes_pass(job):
    assert quote_in("Design PostgreSQL schemas and write efficient SQL.", job.description)
    assert quote_in("design postgresql schemas   and write efficient sql", job.description)


def test_made_up_quote_fails(job):
    assert not quote_in("This role is based in Mumbai, on-site.", job.description)
    assert not quote_in("8.5 CGPA and above", job.description)  # a changed number never passes


def test_claim_cannot_add_a_place_or_number(job, resume):
    assert claim_ok("The role is on-site in Hyderabad.", job.description, resume)
    assert not claim_ok("The role is in Mumbai.", job.description, resume)
    assert not claim_ok("They want 3 years of Kafka.", job.description, resume)
