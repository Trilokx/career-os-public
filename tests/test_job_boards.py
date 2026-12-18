from src.pipeline.normalize import normalize_row
from src.sources.job_boards import SOURCE_NAME, JobBoardsSource, board_row, queries

INDEED_JOB = {
    "id": "in-1", "site": "indeed", "job_url": "https://nl.indeed.com/viewjob?jk=1", "job_url_direct": "https://werkenbij.example.nl/1",
    "title": "Functioneel Beheerder Business Intelligence", "company": "Ministerie van Defensie", "location": "Utrecht, UT, NL",
    "date_posted": "2026-10-03", "job_type": "fulltime", "min_amount": float("nan"), "max_amount": float("nan"), "currency": float("nan"),
    "is_remote": False, "description": "Je beheert de BI-applicaties en ondersteunt gebruikers.", "interval": float("nan"),
}


class Frame:
    def __init__(self, rows):
        self.rows = rows

    def to_dict(self, _orient):
        return self.rows


def test_queries_cover_every_track_and_add_remote_searches(config_v2):
    dutch, remote = queries(config_v2, 6)
    assert len(dutch) == 6 and len(set(dutch)) == 6
    assert remote and all(t in str(config_v2.career_tracks.model_dump()) for t in remote)


def test_board_rows_normalise_like_any_other_source():
    row = board_row(INDEED_JOB)
    assert row["country"] == "NL" and row["salary_min"] is None and row["_discovery_source"] == SOURCE_NAME
    job = normalize_row(row, row["_discovery_source"])
    assert job.title == INDEED_JOB["title"] and job.company == "Ministerie van Defensie" and job.source == SOURCE_NAME
    assert job.apply_url == "https://werkenbij.example.nl/1"


def test_a_blocked_board_backs_off_and_never_stops_the_scan(config_v2):
    calls = []

    def scrape(site_name, search_term, **_options):
        calls.append(site_name[0])
        if site_name[0] == "linkedin":
            raise RuntimeError("429 Too Many Requests")
        return Frame([INDEED_JOB])

    result = JobBoardsSource(scrape=scrape).fetch(config_v2)
    assert result.rows and all(r["ats_type"] == "indeed" for r in result.rows)
    assert calls.count("linkedin") == 1  # stopped asking LinkedIn after the first 429
    assert len(result.errors) == 1


def test_linkedin_jobs_count_only_with_a_direct_apply_link():
    from src.sources.job_boards import applicable
    assert applicable({"site": "indeed", "job_url_direct": None})
    assert not applicable({"site": "linkedin", "job_url_direct": None})
    assert not applicable({"site": "linkedin", "job_url_direct": float("nan")})
    assert not applicable({"site": "linkedin", "job_url_direct": "https://www.linkedin.com/jobs/view/1"})
    assert applicable({"site": "linkedin", "job_url_direct": "https://careers.example.nl/vacature/1"})
