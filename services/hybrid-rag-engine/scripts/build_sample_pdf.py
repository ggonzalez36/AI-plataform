"""Builds samples/insurance/home_policy.pdf, a synthetic two-page policy (needs fpdf2)."""
from pathlib import Path

from fpdf import FPDF

PAGES = [
    ("Homeowners Policy (synthetic sample)", [
        "Dwelling coverage: the house is insured for up to 350,000 USD against fire, wind and hail.",
        "Personal property: furniture and electronics are covered up to 100,000 USD. "
        "Jewelry has a sublimit of 1,500 USD unless it is scheduled separately.",
    ]),
    ("Water damage and cancellation", [
        "Water damage: sudden pipe bursts are covered with a 1,000 USD deductible. "
        "Flood and gradual leaks are excluded and require a separate flood policy.",
        "Cancellation: the policyholder may cancel at any time with 30 days written notice "
        "and receives a pro rata refund of the premium.",
    ]),
]


def main() -> None:
    pdf = FPDF()
    for heading, paragraphs in PAGES:
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 16)
        pdf.multi_cell(0, 10, heading, new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", size=12)
        for paragraph in paragraphs:
            pdf.ln(4)
            pdf.multi_cell(0, 7, paragraph, new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(Path(__file__).parents[1] / "samples" / "insurance" / "home_policy.pdf"))


if __name__ == "__main__":
    main()
