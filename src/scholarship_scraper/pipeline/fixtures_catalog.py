"""Realistic HTML snapshots of all 19 built-in scholarship portals for offline seeding and contract tests."""

from __future__ import annotations

import httpx

from scholarship_scraper.fetcher.browser import (
    compute_sha256,
    detect_active_challenge,
    extract_clean_text_from_html,
)
from scholarship_scraper.models import DocumentType, FetchedContent, FetchStatus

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
    "https://slasonline.up.edu.ph/": """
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
    "https://ati2.da.gov.ph/ati-main/content/scholarships_updated": """
    <!DOCTYPE html>
    <html lang="en">
    <head><title>DA-ATI Scholarships - EAsY Agri</title></head>
    <body>
      <article class="scholarship-card">
        <h2>DA-ATI Educational Assistance for the Youth in Agriculture (EAsY Agri) AY 2026-2027</h2>
        <p class="description">
          Agricultural Training Institute (ATI) undergraduate scholarship supporting children of
          smallholder farmers and fisherfolk pursuing Agriculture, Fisheries, Forestry, and
          Agricultural Biosystems Engineering across State Universities and Colleges nationwide.
        </p>
        <span class="application-deadline" data-deadline="2027-05-15">May 15, 2027</span>
        <span class="status" data-status="open">Open</span>
        <ul class="eligibility">
          <li>Filipino citizen and child of a registered smallholder farmer or fisherfolk.</li>
          <li>Graduating Senior High School student or incoming freshman with GWA of at least 85%.</li>
          <li>Must pursue Agriculture, Fisheries, Forestry, or Engineering in a state university nationwide.</li>
        </ul>
        <ul class="benefits">
          <li>Tuition and school fees subsidy up to PHP 40,000 per academic year.</li>
          <li>Monthly living allowance / stipend of PHP 6,000 per month.</li>
          <li>Book and thesis allowance of PHP 10,000 per academic year.</li>
        </ul>
        <ul class="requirements">
          <li>PSA Birth Certificate</li>
          <li>Senior High School Report Card (Form 138)</li>
          <li>Certificate of Good Moral Character</li>
          <li>Proof of Farmer/Fisherfolk Registration (RSBSA) and Proof of Income</li>
        </ul>
        <a class="apply-link" href="https://ati2.da.gov.ph/ati-main/content/scholarships_updated">Apply via DA-ATI</a>
      </article>
    </body>
    </html>
    """,
    "https://quezoncity.gov.ph/program/qc-scholarship-program/": """
    <!DOCTYPE html>
    <html lang="en">
    <head><title>QC Scholarship Program (QCSP) - Quezon City Government QCYDO</title></head>
    <body>
      <article class="scholarship-card">
        <h2>Quezon City Scholarship Program (QCSP) AY 2026-2027</h2>
        <p class="description">
          Administered by the Quezon City Youth Development Office (QCYDO), providing tuition grants
          and living stipends to deserving Quezon City residents in Metro Manila (NCR) across Senior
          High School, tertiary undergraduate, vocational, and postgraduate tracks.
        </p>
        <span class="application-deadline" data-deadline="2027-06-20">June 20, 2027</span>
        <span class="status" data-status="open">Open</span>
        <ul class="eligibility">
          <li>Filipino citizen and bona fide resident of Quezon City, Metro Manila (NCR).</li>
          <li>Graduating Senior High School student or undergraduate college student with GWA of at least 88%.</li>
          <li>Combined annual household income must not exceed PHP 350,000 for Economic Scholarship track.</li>
        </ul>
        <ul class="benefits">
          <li>Tuition grant up to PHP 40,000 per academic year.</li>
          <li>Semestral living stipend of PHP 10,000 per semester.</li>
        </ul>
        <ul class="requirements">
          <li>QCitizen ID and Proof of Quezon City Residency</li>
          <li>Report Card (Form 138) or Transcript of Records</li>
          <li>Latest Income Tax Return (ITR) or Certificate of Indigency</li>
        </ul>
        <a class="apply-link" href="https://quezoncity.gov.ph/program/qc-scholarship-program/">Apply via QCYDO</a>
      </article>
    </body>
    </html>
    """,
    "https://www.facebook.com/people/CMO-AklatEdukar-Gensan/61557039060431/": """
    <!DOCTYPE html>
    <html lang="en">
    <head><title>CMO-Aklat/Edukar Gensan | General Santos City | Facebook</title></head>
    <body>
      <article class="scholarship-card">
        <h2>EduKAR Scholarship Program AY 2026-2027</h2>
        <p class="description">
          Local government college scholarship administered by the City Mayor's Office - AKLAT (EduKAR)
          of General Santos City (SOCCSKSARGEN) offering semestral tuition fee subsidies and monthly
          living stipends to bona fide General Santos City college students.
        </p>
        <span class="application-start" data-application-start="2027-04-15">April 15, 2027</span>
        <span class="application-deadline" data-deadline="2027-04-22">April 21–22, 2027</span>
        <span class="status" data-status="open">Open</span>
        <ul class="eligibility">
          <li>Must be a Filipino citizen.</li>
          <li>Must be a resident of General Santos City (SOCCSKSARGEN) for at least three (3) years prior to the start of the school year.</li>
          <li>Must be a registered voter of General Santos City, or parent/guardian must be a registered voter of General Santos City.</li>
          <li>Must have an academic weighted average (GWA) of at least 80% with no failing grade in any subject during the last two semesters.</li>
          <li>Exclusively for incoming first-year, second-year, third-year, and fourth-year college students who are not degree graduates or recipients of other scholarships.</li>
        </ul>
        <ul class="benefits">
          <li>Tuition fee subsidy up to PHP 20,000 per semester.</li>
          <li>Monthly stipend / living allowance of PHP 2,000 per month.</li>
        </ul>
        <ul class="requirements">
          <li>Completed EduKAR Scholarship Application Form with passport-size ID photo</li>
          <li>Certificate of Good Moral Character and Latest Report Card / Grades</li>
          <li>Proof of General Santos City Residency and Voter Registration</li>
        </ul>
        <a class="apply-link" href="https://www.facebook.com/people/CMO-AklatEdukar-Gensan/61557039060431/">Apply via CMO-Aklat/EduKAR GenSan</a>
      </article>
    </body>
    </html>
    """,
    "https://www.megaworldfoundation.com/scholarship_program": """
    <!DOCTYPE html>
    <html lang="en">
    <head><title>Megaworld Foundation College Scholarship Program</title></head>
    <body>
      <article class="scholarship-card">
        <h2>Megaworld Foundation College Scholarship Program AY 2026-2027</h2>
        <p class="description">
          Full college scholarship by Megaworld Foundation supporting deserving Filipino students
          across partner universities nationwide with full tuition, allowances, and career pathways.
        </p>
        <span class="application-deadline" data-deadline="2027-04-30">April 30, 2027</span>
        <span class="status" data-status="open">Open</span>
        <ul class="eligibility">
          <li>Filipino citizen and graduating Senior High School student or incoming freshman with GWA of at least 85%.</li>
          <li>Combined annual household income must not exceed PHP 300,000.</li>
          <li>Admitted to or enrolled in a Megaworld Foundation partner university nationwide.</li>
        </ul>
        <ul class="benefits">
          <li>100% full tuition fee subsidy at partner universities.</li>
          <li>Semestral living allowance of PHP 15,000 per semester via ATM card.</li>
        </ul>
        <ul class="requirements">
          <li>Senior High School Final Grade Report Card (Form 138)</li>
          <li>University Admission Letter or Certificate of Enrollment</li>
          <li>Income Tax Return (ITR), Payslips, or Certificate of Indigency</li>
          <li>PSA Birth Certificate and Utility Bills</li>
        </ul>
        <a class="apply-link" href="https://www.megaworldfoundation.com/scholar-portal">Megaworld Scholars Portal</a>
      </article>
    </body>
    </html>
    """,
    "https://www.gokongweibrothersfoundation.org/programs/gbf-stem-scholarship-for-excellence": """
    <!DOCTYPE html>
    <html lang="en">
    <head><title>GBF STEM-College Scholarship - Gokongwei Brothers Foundation</title></head>
    <body>
      <article class="scholarship-card">
        <h2>GBF STEM-College Scholarship AY 2026-2027</h2>
        <p class="description">
          Gokongwei Brothers Foundation (GBF) college scholarship awarding financial assistance,
          leadership development, and Gokongwei Group career opportunities to outstanding Filipino
          students pursuing STEM, Engineering, Computer Science, Information Technology, Chemistry, and Accountancy.
        </p>
        <span class="application-deadline" data-deadline="2027-05-30">May 30, 2027</span>
        <span class="status" data-status="open">Open</span>
        <ul class="eligibility">
          <li>Filipino citizen and incoming freshman or undergraduate college student with GWA of at least 90%.</li>
          <li>Annual household income must not exceed PHP 350,000 and demonstrates need for financial assistance.</li>
          <li>Pursuing Engineering, Computer Science, Information Technology, Chemistry, or Accountancy nationwide.</li>
        </ul>
        <ul class="benefits">
          <li>Annual tuition and financial grant up to PHP 80,000 per academic year.</li>
          <li>Leadership training, upskilling programs, and OJT opportunities within the Gokongwei Group.</li>
        </ul>
        <ul class="requirements">
          <li>Certified True Copy of Grades or Report Card (Form 138)</li>
          <li>Proof of Household Income / Income Tax Return (ITR)</li>
          <li>Certificate of Good Moral Character and School Enrollment Proof</li>
        </ul>
        <a class="apply-link" href="https://www.gokongweibrothersfoundation.org/programs/gbf-stem-scholarship-for-excellence">Apply for GBF STEM</a>
      </article>
    </body>
    </html>
    """,
    "https://ayalafoundation.org/programs/scholarships/": """
    <!DOCTYPE html>
    <html lang="en">
    <head><title>Ayala Foundation Scholarships - U-GO Scholar Grant</title></head>
    <body>
      <article class="scholarship-card">
        <h2>Ayala Foundation U-GO Scholar Grant AY 2026-2027</h2>
        <p class="description">
          Higher education scholarship implemented in the Philippines by Ayala Foundation in
          partnership with U-GO to help high-potential young Filipino women cover lodging,
          transportation, food, and essential college expenses nationwide.
        </p>
        <span class="application-deadline" data-deadline="2027-05-20">May 20, 2027</span>
        <span class="status" data-status="open">Open</span>
        <ul class="eligibility">
          <li>Filipino citizen (high-potential young Filipino woman) enrolled as an incoming freshman or undergraduate college student.</li>
          <li>General Weighted Average (GWA) of at least 88%.</li>
          <li>Combined annual household income must not exceed PHP 300,000.</li>
        </ul>
        <ul class="benefits">
          <li>Annual living, lodging, transportation, and school expense stipend of PHP 45,000 per academic year.</li>
          <li>Mentorship and scholar development sessions facilitated by Ayala Foundation.</li>
        </ul>
        <ul class="requirements">
          <li>Report Card (Form 138) or Latest Certified Copy of Grades</li>
          <li>Proof of Enrollment at a Recognized Philippine University</li>
          <li>Proof of Household Income or Certificate of Indigency</li>
        </ul>
        <a class="apply-link" href="https://ayalafoundation.org/programs/scholarships/">Learn More at Ayala Foundation</a>
      </article>
    </body>
    </html>
    """,
    "https://www.ust.edu.ph/administrative-offices/office-for-student-affairs/": """
    <!DOCTYPE html>
    <html lang="en">
    <head><title>Office for Student Affairs - University of Santo Tomas Scholarships</title></head>
    <body>
      <article class="scholarship-card">
        <h2>UST Santo Tomas Academic Scholarship AY 2026-2027</h2>
        <p class="description">
          Academic merit scholarship managed by the University of Santo Tomas Office for Student
          Affairs (OSA) for top-ranking Senior High School graduates and undergraduate scholars.
        </p>
        <span class="application-deadline" data-deadline="2027-05-10">May 10, 2027</span>
        <span class="status" data-status="open">Open</span>
        <ul class="eligibility">
          <li>Filipino citizen and graduating Senior High School student with GWA of at least 95%.</li>
          <li>Admitted as an incoming college freshman at the University of Santo Tomas.</li>
        </ul>
        <ul class="benefits">
          <li>100% full tuition and school fees waiver at the University of Santo Tomas.</li>
        </ul>
        <ul class="requirements">
          <li>USTET Qualification and Confirmation of Enrollment</li>
          <li>Senior High School Report Card (Form 138) and Certificate of Honors</li>
          <li>Certificate of Good Moral Character</li>
        </ul>
        <a class="apply-link" href="https://www.ust.edu.ph/administrative-offices/office-for-student-affairs/">UST OSA Scholarships</a>
      </article>
      <article class="scholarship-card">
        <h2>UST San Martin de Porres Equity Scholarship AY 2026-2027</h2>
        <p class="description">
          Need-based equity scholarship offered by the University of Santo Tomas Office for Student
          Affairs for deserving Filipino college students requiring financial assistance.
        </p>
        <span class="application-deadline" data-deadline="2027-05-25">May 25, 2027</span>
        <span class="status" data-status="open">Open</span>
        <ul class="eligibility">
          <li>Filipino citizen enrolled as an incoming freshman or undergraduate college student at UST.</li>
          <li>General Weighted Average (GWA) of at least 88%.</li>
          <li>Combined annual household income must not exceed PHP 360,000.</li>
        </ul>
        <ul class="benefits">
          <li>Partial to 100% tuition fee assistance grant at the University of Santo Tomas.</li>
        </ul>
        <ul class="requirements">
          <li>Certified Copy of Grades or Form 138</li>
          <li>Parents' Latest Income Tax Return (ITR) or Certificate of Tax Exemption</li>
          <li>PSA Birth Certificate and Certificate of Good Moral Character</li>
        </ul>
        <a class="apply-link" href="https://www.ust.edu.ph/administrative-offices/office-for-student-affairs/">Apply via UST OSA</a>
      </article>
    </body>
    </html>
    """,
    "https://www.mapua.edu.ph/scholarship-and-financial-aid/": """
    <!DOCTYPE html>
    <html lang="en">
    <head><title>Scholarships &amp; Financial Aid - Mapua University</title></head>
    <body>
      <article class="scholarship-card">
        <h2>Don Tomas Mapúa Scholarship AY 2026-2027</h2>
        <p class="description">
          Premier entrance merit scholarship at Mapua University for Senior High School Highest
          Honors graduates enrolling in Engineering, Computer Science, Information Technology, and STEM programs.
        </p>
        <span class="application-start" data-application-start="2027-03-29">March 29, 2027</span>
        <span class="application-deadline" data-deadline="2027-08-06">August 6, 2027</span>
        <span class="status" data-status="open">Open</span>
        <ul class="eligibility">
          <li>Filipino citizen and graduating Senior High School student with Highest Honors and GWA of at least 98%.</li>
          <li>Enrolling in Engineering, Computer Science, Information Technology, or STEM at Mapua University.</li>
        </ul>
        <ul class="benefits">
          <li>100% full tuition fee discount for two consecutive terms, renewable upon maintaining academic retention.</li>
        </ul>
        <ul class="requirements">
          <li>Grade 12 Report Card (Form 138) and Certificate of Highest Honors</li>
          <li>Certificate of Good Moral Character</li>
        </ul>
        <a class="apply-link" href="https://www.mapua.edu.ph/scholarship-and-financial-aid/">Apply at Mapua</a>
      </article>
      <article class="scholarship-card">
        <h2>Alfonso T. Yuchengco (ATY) Scholarship AY 2026-2027</h2>
        <p class="description">
          Merit and financial assistance scholarship at Mapua University providing tuition discounts
          and an annual living stipend for deserving incoming freshmen and undergraduate students.
        </p>
        <span class="application-start" data-application-start="2027-03-01">March 1, 2027</span>
        <span class="application-deadline" data-deadline="2027-05-07">May 7, 2027</span>
        <span class="status" data-status="open">Open</span>
        <ul class="eligibility">
          <li>Filipino citizen enrolled as an incoming freshman or undergraduate college student at Mapua University.</li>
          <li>General Weighted Average (GWA) of at least 90%.</li>
          <li>Combined annual household income must not exceed PHP 400,000.</li>
        </ul>
        <ul class="benefits">
          <li>40% tuition fee discount at Mapua University.</li>
          <li>Annual stipend of PHP 40,000 per academic year.</li>
        </ul>
        <ul class="requirements">
          <li>Report Card (Form 138) or Transcript of Records</li>
          <li>Latest Income Tax Return (ITR) or Proof of Household Income</li>
          <li>PSA Birth Certificate</li>
        </ul>
        <a class="apply-link" href="https://www.mapua.edu.ph/scholarship-and-financial-aid/">Apply for ATY Scholarship</a>
      </article>
    </body>
    </html>
    """,
    "https://www.fulbright.org.ph/index.php/services/grants-for-filipinos": """
    <!DOCTYPE html>
    <html lang="en">
    <head><title>Fulbright Philippines - Grants for Filipinos</title></head>
    <body>
      <article class="scholarship-card">
        <h2>Fulbright Foreign Student Program (Philippines) AY 2027-2028</h2>
        <p class="description">
          Flagship graduate scholarship administered by Fulbright Philippines (PAEF) enabling
          Filipinos to pursue master's or doctoral studies and dissertation research in the United States.
        </p>
        <span class="application-deadline" data-deadline="2027-04-30">April 30, 2027</span>
        <span class="status" data-status="open">Open</span>
        <ul class="eligibility">
          <li>Must be a Filipino citizen residing in the Philippines.</li>
          <li>College graduate pursuing a master's or doctoral postgraduate degree in the United States.</li>
          <li>At least two years of professional work experience and commitment to return to the Philippines.</li>
        </ul>
        <ul class="benefits">
          <li>Full tuition and university fees coverage for graduate study in the United States.</li>
          <li>Monthly living allowance / stipend, round-trip international travel, health insurance, and book allowance.</li>
        </ul>
        <ul class="requirements">
          <li>Official Transcript of Records (TOR) and Diploma</li>
          <li>Curriculum Vitae, Study Objective, and Personal Statement Essays</li>
          <li>Three Letters of Reference and English Proficiency Test Scores</li>
        </ul>
        <a class="apply-link" href="https://www.fulbright.org.ph/index.php/services/grants-for-filipinos">Apply via Fulbright Philippines</a>
      </article>
    </body>
    </html>
    """,
    "https://www.studyinjapan.go.jp/en/planning/scholarships/mext-scholarships/": """
    <!DOCTYPE html>
    <html lang="en">
    <head><title>Japanese Government (MEXT) Scholarship - Study in Japan</title></head>
    <body>
      <article class="scholarship-card">
        <h2>Japanese Government (MEXT) Scholarship 2027</h2>
        <p class="description">
          Fully funded Japanese Government (Monbukagakusho / MEXT) scholarship accessible via
          Embassy Recommendation in the Philippines for undergraduate, graduate research, and
          specialized training students studying in Japan.
        </p>
        <span class="application-deadline" data-deadline="2027-05-28">May 28, 2027</span>
        <span class="status" data-status="open">Open</span>
        <ul class="eligibility">
          <li>Filipino citizen eligible to apply via Embassy Recommendation in the Philippines.</li>
          <li>Graduating Senior High School student (undergraduate track) or college graduate pursuing master's or doctoral research studies with GWA of at least 90%.</li>
        </ul>
        <ul class="benefits">
          <li>100% exemption from application, admission, and university tuition fees in Japan.</li>
          <li>Monthly living stipend and round-trip international travel between the Philippines and Japan.</li>
        </ul>
        <ul class="requirements">
          <li>Completed MEXT Application Form and Field of Study / Research Plan</li>
          <li>Certified Academic Transcript of Records or Senior High School Form 138</li>
          <li>Recommendation Letter and Medical Certificate</li>
        </ul>
        <a class="apply-link" href="https://www.studyinjapan.go.jp/en/planning/scholarships/mext-scholarships/">MEXT Official Guidelines</a>
      </article>
    </body>
    </html>
    """,
    "https://erasmus-plus.ec.europa.eu/opportunities/individuals/students/erasmus-mundus-joint-masters": """
    <!DOCTYPE html>
    <html lang="en">
    <head><title>Erasmus Mundus Joint Masters Scholarships - Erasmus+</title></head>
    <body>
      <article class="scholarship-card">
        <h2>Erasmus Mundus Joint Masters Scholarship AY 2026-2027</h2>
        <p class="description">
          European Union Erasmus+ flagship graduate scholarship funding full master's studies across
          consortia of European universities, open to top-ranked applicants from the Philippines and worldwide.
        </p>
        <span class="application-deadline" data-deadline="2027-03-15">March 15, 2027</span>
        <span class="status" data-status="open">Open</span>
        <ul class="eligibility">
          <li>Open to applicants from the Philippines and worldwide holding a completed first higher education degree applying for a master's postgraduate program.</li>
          <li>Strong academic record and English proficiency meeting host consortium admission standards.</li>
        </ul>
        <ul class="benefits">
          <li>Full tuition and participation costs waiver across partner European universities.</li>
          <li>Monthly living allowance plus international travel and visa installation contribution.</li>
        </ul>
        <ul class="requirements">
          <li>Official Transcript of Records (TOR) and Degree Diploma</li>
          <li>Motivation Letter, Curriculum Vitae, and Two Academic References</li>
          <li>Valid Passport and English Language Proficiency Certificate</li>
        </ul>
        <a class="apply-link" href="https://erasmus-plus.ec.europa.eu/opportunities/individuals/students/erasmus-mundus-joint-masters">Explore Erasmus Mundus Catalogue</a>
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


class FixtureBrowserFetcher:
    """Offline BrowserFetcher stand-in backed by curated HTML fixtures for tests and --seed-curated."""

    def __init__(self, overrides: dict[str, str] | None = None) -> None:
        self._mapping = {**FIXTURE_HTML_BY_URL, **(overrides or {})}

    @property
    def active_engine_name(self) -> str:
        return "fixture-browser"

    def fetch(self, url: str, wait_selector: str | None = None) -> FetchedContent:
        _ = wait_selector
        raw_html = self._mapping.get(url)
        if raw_html is None:
            return FetchedContent(
                url=url,
                canonical_url=url,
                status=FetchStatus.ERROR,
                status_code=404,
                document_type=DocumentType.HTML,
                engine_used="fixture-browser",
                error_message="Fixture URL not found",
            )
        if detect_active_challenge(raw_html):
            return FetchedContent(
                url=url,
                canonical_url=url,
                status=FetchStatus.BLOCKED_CHALLENGE,
                status_code=403,
                document_type=DocumentType.HTML,
                engine_used="fixture-browser",
                error_message="Blocked by active CAPTCHA/Turnstile human verification challenge.",
            )
        text_content = extract_clean_text_from_html(raw_html)
        return FetchedContent(
            url=url,
            canonical_url=url,
            status=FetchStatus.OK,
            status_code=200,
            document_type=DocumentType.HTML,
            raw_html=raw_html,
            text_content=text_content,
            content_hash=compute_sha256(text_content or raw_html),
            engine_used="fixture-browser",
        )

    def close(self) -> None:
        return None


def build_fixture_browser_fetcher(
    overrides: dict[str, str] | None = None,
) -> FixtureBrowserFetcher:
    return FixtureBrowserFetcher(overrides=overrides)
