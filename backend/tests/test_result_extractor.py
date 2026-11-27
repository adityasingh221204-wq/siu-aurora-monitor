"""Result extraction tests.

The HTML fixture below is a structural test fixture, NOT portal data. It exists
to verify header-driven column mapping and must never be presented as a real
result.
"""

from app.integrations.siu.result_extractor import extract_result, looks_like_result

STRUCTURAL_FIXTURE = """
<html><body>
<h3>Statement of Marks</h3>
<table>
  <tr><th>Student Name</th><td>TEST FIXTURE</td></tr>
  <tr><th>PRN</th><td>12345678901</td></tr>
  <tr><th>Programme</th><td>B.Tech Computer Science</td></tr>
  <tr><th>Semester</th><td>V</td></tr>
</table>
<table>
  <tr><th>Sr</th><th>Subject Code</th><th>Subject Name</th><th>Credits</th><th>Grade</th><th>Status</th></tr>
  <tr><td>1</td><td>CS501</td><td>Operating Systems</td><td>4</td><td>A</td><td>PASS</td></tr>
  <tr><td>2</td><td>CS502</td><td>Computer Networks</td><td>3</td><td>F</td><td>FAIL</td></tr>
</table>
<p>SGPA: 7.75</p><p>CGPA: 7.40</p><p>Result: PASS</p>
</body></html>
"""


def test_looks_like_result_rejects_error_pages():
    assert looks_like_result("Result not available !!") is False
    assert looks_like_result("") is False
    assert looks_like_result("<html><body>under maintenance</body></html>") is False


def test_looks_like_result_accepts_subject_table():
    assert looks_like_result(STRUCTURAL_FIXTURE) is True


def test_extraction_maps_columns_by_header():
    result = extract_result(STRUCTURAL_FIXTURE, base_url="https://siuexam.siu.edu.in", season="October 2026")
    assert result.semester == 5
    assert result.sgpa == 7.75
    assert result.cgpa == 7.40
    assert result.status == "PASS"
    assert len(result.subjects) == 2

    operating_systems = result.subjects[0]
    assert operating_systems.code == "CS501"
    assert operating_systems.name == "Operating Systems"
    assert operating_systems.grade == "A"
    assert operating_systems.credits == 4.0
    assert operating_systems.is_backlog is False

    networks = result.subjects[1]
    assert networks.is_backlog is True
    assert networks.grade == "F"

    assert result.prn_masked.endswith("8901")
    assert "12345678901" not in (result.prn_masked or "")


def test_missing_values_are_not_invented():
    minimal = """
    <html><body><table>
      <tr><th>Subject Name</th><th>Grade</th></tr>
      <tr><td>Physics</td><td>B</td></tr>
    </table></body></html>
    """
    result = extract_result(minimal, base_url="https://siuexam.siu.edu.in")
    assert result.subjects[0].marks is None
    assert result.sgpa is None
    assert result.cgpa is None
    assert result.notes["sgpa_source"] == "unavailable"


def test_document_candidates_are_discovered():
    html = STRUCTURAL_FIXTURE.replace(
        "</body>",
        "<input type='hidden' id='tmflnm' value='/rsstd/tmp/result_1.pdf'></body>",
    )
    result = extract_result(html, base_url="https://siuexam.siu.edu.in")
    assert any(str(u).endswith("result_1.pdf") for u in result.notes["document_candidates"])


def test_raw_hash_is_recorded():
    result = extract_result(STRUCTURAL_FIXTURE, base_url="x")
    assert result.raw_sha256 and len(result.raw_sha256) == 64
