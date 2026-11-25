"""Realistic HTML and PDF snapshots of the 8 Tier-1 Philippine scholarship portals for offline seeding and contract tests."""

from __future__ import annotations

import httpx

FIXTURE_HTML_BY_URL: dict[str, str] = {
    "https://ched.gov.ph/stufaps/": """
    <!DOCTYPE html>
    <html lang="en">
    <head><title>CHED Student Financial Assistance Programs (StuFAPs)</title></head>
    <body>
      <main>
        <article class="scholarship-card" data-scholarship="cmsp">
          <h2 class="scholarship-title">CHED Merit Scholarship Program (CMSP) AY 2026-2027</h2>
          <p class="description">
            National merit-based scholarship for incoming college freshmen in CHED priority STEM,
            agriculture, engineering, and information technology courses across the Philippines.
          </p>
          <span class="application-start" data-application-start="2026-03-01">March 1, 2026</span>
          <span class="application-deadline" data-deadline="2027-05-31">Deadline: May 31, 2027</span>
          <span class="status" data-status="open">Open</span>
          <h4>Eligibility</h4>
          <ul class="eligibility">
            <li>Must be a Filipino citizen.</li>
            <li>Graduating Senior High School student or incoming college freshman.</li>
            <li>General Weighted Average (GWA) of at least 93% for Half Merit or 96% for Full Merit.</li>
            <li>Combined annual household income must not exceed PHP 400,000.</li>
          </ul>
          <h4>Benefits</h4>
          <ul class="benefits">
            <li>Tuition and other school fees subsidy up to PHP 40,000 per academic year.</li>
            <li>Living allowance / stipend of PHP 70,000 per academic year.</li>
            <li>Book and connectivity allowance of PHP 10,000 per academic year.</li>
          </ul>
          <h4>Requirements</h4>
          <ul class="requirements">
            <li>PSA Birth Certificate</li>
            <li>Certified true copy of Grade 11 and Grade 12 Report Card (Form 138)</li>
            <li>Latest Income Tax Return (ITR) or BIR Certificate of Tax Exemption / Indigency</li>
            <li>Certificate of Good Moral Character</li>
          </ul>
          <a class="apply-link" href="https://ched.gov.ph/stufaps/apply">Apply for CMSP</a>
        </article>
      </main>
    </body>
    </html>
    """,
    "https://sei.dost.gov.ph/": """
    <!DOCTYPE html>
    <html lang="en">
    <head><title>DOST-SEI Science and Technology Undergraduate Scholarships</title></head>
    <body>
      <section class="scholarship-card">
        <h2>DOST-SEI S&amp;T Undergraduate Scholarship AY 2026-2027</h2>
        <p class="description">
          Science and Technology undergraduate scholarship under RA 7687 and Merit programs for incoming
          freshmen pursuing Computer Science, Information Technology, Engineering, Mathematics, Biology, Chemistry, and Physics.
        </p>
        <div class="application-start">Opening Date: October 15, 2026</div>
        <div class="application-deadline">Application Deadline: April 30, 2027</div>
        <div class="status" data-status="open">Open</div>
        <h3>Qualifications</h3>
        <ul class="eligibility">
          <li>Natural-born Filipino citizen.</li>
          <li>Graduating Senior High School student belonging to the STEM strand or top 5% of non-STEM class with GWA of at least 90%.</li>
          <li>Must pursue a priority Science and Technology, Engineering, or Computer Science course nationwide.</li>
        </ul>
        <h3>Privileges</h3>
        <ul class="benefits">
          <li>Tuition and other school fees subsidy of PHP 40,000 per academic year.</li>
          <li>Monthly living allowance / stipend of PHP 8,000 per month.</li>
          <li>Learning materials and connectivity allowance of PHP 10,000 per academic year.</li>
          <li>One-time thesis allowance of PHP 10,000.</li>
        </ul>
        <h3>Requirements</h3>
        <ul class="requirements">
          <li>PSA Birth Certificate</li>
          <li>Senior High School Form 138 / Report Card</li>
          <li>Certificate of Good Moral Character</li>
          <li>Parents' 2025 Income Tax Return (ITR) or Certificate of Indigency (for RA 7687)</li>
        </ul>
        <a class="apply-link" href="https://ugrad.science-scholarships.ph">Online Application Portal</a>
      </section>
    </body>
    </html>
    """,
    "https://unifast.gov.ph/": """
    <!DOCTYPE html>
    <html lang="en">
    <head><title>UniFAST Tertiary Education Subsidy (TES) and TDP</title></head>
    <body>
      <article class="scholarship-card">
        <h2>Tertiary Education Subsidy (TES) AY 2026-2027</h2>
        <p class="description">
          Grants-in-aid program under RA 10931 supporting financially disadvantaged Filipino undergraduate
          college students enrolled in SUCs, LUCs, and CHED-recognized private HEIs nationwide.
        </p>
        <span class="application-deadline" data-deadline="2027-06-15">June 15, 2027</span>
        <span class="status" data-status="open">Open</span>
        <ul class="eligibility">
          <li>Filipino citizen enrolled in an undergraduate degree program.</li>
          <li>Prioritized for Listahanan / Pantawid Pamilyang Pilipino Program (4Ps) households with combined annual income up to PHP 300,000.</li>
        </ul>
        <ul class="benefits">
          <li>Subsidy of PHP 20,000 per academic year for students in SUCs/LUCs or PHP 27,000 in private HEIs.</li>
        </ul>
        <ul class="requirements">
          <li>Certificate of Registration / Enrollment (COR)</li>
          <li>Certificate of Indigency or DSWD 4Ps ID</li>
          <li>PSA Birth Certificate</li>
        </ul>
      </article>
      <article class="scholarship-card">
        <h2>CHED-UniFAST Tulong Dunong Program (TDP-TES) AY 2026-2027</h2>
        <p class="description">
          Financial assistance grant for qualified tertiary and undergraduate students in public and private higher education institutions.
        </p>
        <span class="application-deadline" data-deadline="2027-06-30">June 30, 2027</span>
        <span class="status" data-status="open">Open</span>
        <ul class="eligibility">
          <li>Filipino citizen enrolled as an undergraduate college student.</li>
          <li>Combined annual household income must not exceed PHP 400,000.</li>
        </ul>
        <ul class="benefits">
          <li>Financial grant of PHP 15,000 per academic year (PHP 7,500 per semester).</li>
        </ul>
        <ul class="requirements">
          <li>Certificate of Enrollment / Registration</li>
          <li>Latest Income Tax Return or Certificate of Indigency</li>
        </ul>
      </article>
    </body>
    </html>
    """,
    "https://www.tesda.gov.ph/About/TESDA/1280": """
    <!DOCTYPE html>
    <html lang="en">
    <head><title>TESDA Scholarship Programs - TWSP, STEP, PESFA</title></head>
    <body>
      <div class="scholarship-card">
        <h2>Training for Work Scholarship Program (TWSP) 2027</h2>
        <p class="description">
          TESDA technical-vocational training scholarship driving immediate employment in priority
          ICT, construction, agriculture, and manufacturing qualifications nationwide.
        </p>
        <span class="application-deadline" data-deadline="2027-12-15">December 15, 2027</span>
        <span class="status" data-status="open">Open</span>
        <ul class="eligibility">
          <li>Must be a Filipino citizen aged 18 years old and above pursuing technical-vocational / TVET training.</li>
        </ul>
        <ul class="benefits">
          <li>Free technical-vocational training and national competency assessment.</li>
          <li>Training support fund / living allowance of PHP 160 per training day.</li>
          <li>Book and workshop uniform allowance of PHP 1,000.</li>
        </ul>
        <ul class="requirements">
          <li>PSA Birth Certificate</li>
          <li>High School Report Card / Transcript of Records</li>
          <li>Valid Government ID Photos</li>
        </ul>
      </div>
    </body>
    </html>
    """,
    "https://osg.up.edu.ph/": """
    <!DOCTYPE html>
    <html lang="en">
    <head><title>University of the Philippines Office of Scholarships and Grants</title></head>
    <body>
      <article class="scholarship-card">
        <h2>UP Lingap Iskolar Program AY 2026-2027</h2>
        <p class="description">
          Comprehensive financial assistance and living support program for financially challenged first-year
          undergraduate students across the University of the Philippines system, including Mindanao and regional qualifiers.
        </p>
        <span class="application-deadline" data-deadline="2027-07-15">July 15, 2027</span>
        <span class="status" data-status="open">Open</span>
        <ul class="eligibility">
          <li>Filipino citizen admitted as an incoming freshman or undergraduate student at the University of the Philippines.</li>
          <li>Combined annual household income must not exceed PHP 250,000.</li>
        </ul>
        <ul class="benefits">
          <li>Full free tuition under RA 10931 plus monthly living stipend of PHP 10,000 per month.</li>
          <li>Book and learning materials allowance of PHP 10,000 per semester.</li>
          <li>Transportation allowance of PHP 5,000 per semester.</li>
        </ul>
        <ul class="requirements">
          <li>UP Admission Notice / Form 5 Registration</li>
          <li>Parents' Income Tax Return or BIR Certificate of Tax Exemption</li>
          <li>PSA Birth Certificate</li>
        </ul>
      </article>
    </body>
    </html>
    """,
    "https://www.ateneo.edu/college/scholarships": """
    <!DOCTYPE html>
    <html lang="en">
    <head><title>Ateneo de Manila College Scholarships and Financial Aid</title></head>
    <body>
      <article class="scholarship-card">
        <h2>Ateneo Freshman Merit Scholarship AY 2026-2027</h2>
        <p class="description">
          Prestigious academic merit award granted to the top applicants of the Ateneo College Entrance Test (ACET)
          from senior high schools nationwide.
        </p>
        <span class="application-deadline" data-deadline="2027-03-31">March 31, 2027</span>
        <span class="status" data-status="open">Open</span>
        <ul class="eligibility">
          <li>Filipino citizen and graduating Senior High School student with GWA of at least 95%.</li>
        </ul>
        <ul class="benefits">
          <li>100% full tuition and fees grant plus annual book and living allowance of PHP 50,000 per year.</li>
        </ul>
        <ul class="requirements">
          <li>Senior High School Report Card (Form 138)</li>
          <li>Certificate of Good Moral Character</li>
        </ul>
      </article>
    </body>
    </html>
    """,
    "https://www.dlsu.edu.ph/admissions/scholarships/": """
    <!DOCTYPE html>
    <html lang="en">
    <head><title>De La Salle University Scholarships - St. La Salle Financial Assistance Grant</title></head>
    <body>
      <article class="scholarship-card">
        <h2>St. La Salle Financial Assistance Grant AY 2026-2027</h2>
        <p class="description">
          Need-based and academic scholarship covering partial to full tuition for deserving Filipino undergraduate
          students admitted to De La Salle University.
        </p>
        <span class="application-deadline" data-deadline="2027-04-15">April 15, 2027</span>
        <span class="status" data-status="open">Open</span>
        <ul class="eligibility">
          <li>Filipino citizen, graduating Senior High School student or incoming freshman with GWA of at least 90%.</li>
          <li>Annual household income must not exceed PHP 700,000.</li>
        </ul>
        <ul class="benefits">
          <li>Up to 100% full tuition and fees waiver at De La Salle University.</li>
        </ul>
        <ul class="requirements">
          <li>Grade 11 and Grade 12 Report Card (Form 138)</li>
          <li>Income Tax Return (ITR) or Certificate of Non-Filing of Income Tax</li>
          <li>PSA Birth Certificate</li>
        </ul>
      </article>
    </body>
    </html>
    """,
    "https://www.sm-foundation.org/what_we_do/college-scholarship-program/": """
    <!DOCTYPE html>
    <html lang="en">
    <head><title>SM Foundation College Scholarship Program</title></head>
    <body>
      <article class="scholarship-card">
        <h2>SM Foundation College Scholarship Program AY 2026-2027</h2>
        <p class="description">
          Full college scholarship for bright and deserving public senior high school graduates pursuing
          Computer Science, Information Technology, Engineering, Accountancy, and Education.
        </p>
        <span class="application-start" data-application-start="2026-02-01">February 1, 2026</span>
        <span class="application-deadline" data-deadline="2027-03-20">March 20, 2027</span>
        <span class="status" data-status="open">Open</span>
        <ul class="eligibility">
          <li>Filipino citizen and graduating Senior High School student with GWA of at least 92%.</li>
          <li>Total annual household income must not exceed PHP 250,000.</li>
          <li>Pursuing Computer Science, Information Technology, Engineering, Accountancy, or Education.</li>
        </ul>
        <ul class="benefits">
          <li>100% full college tuition and miscellaneous fees subsidy.</li>
          <li>Monthly stipend / living allowance of PHP 4,000 per month.</li>
        </ul>
        <ul class="requirements">
          <li>PSA Birth Certificate</li>
          <li>Grade 12 Report Card (Form 138)</li>
          <li>Latest Income Tax Return (ITR) or Certificate of Indigency</li>
          <li>ID Photos and Sketch of Residence</li>
        </ul>
        <a class="apply-link" href="https://scholarship.sm-foundation.org">Apply Online</a>
      </article>
    </body>
    </html>
    """,
}


def build_fixture_transport(overrides: dict[str, str] | None = None) -> httpx.MockTransport:
    mapping = {**FIXTURE_HTML_BY_URL, **(overrides or {})}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url in mapping:
            return httpx.Response(
                status_code=200,
                headers={"Content-Type": "text/html; charset=utf-8"},
                text=mapping[url],
            )
        return httpx.Response(status_code=404, text="Not Found")

    return httpx.MockTransport(handler)
