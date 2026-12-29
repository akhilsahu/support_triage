"""Wander Notes field guide. Each key is both the NPS park code and local photo stem."""
from pathlib import Path

import fitz

PHOTOS = Path(__file__).with_name("assets") / "travel"
PARKS = {
    "yose": (
        "Yosemite Valley",
        "California",
        "Look for the curve of Half Dome above the valley, then trace the drop of Upper Yosemite Fall. For a change of scale, plan a separate visit to the giant sequoias of Mariposa Grove.",
        "NPS / Cindy Jacoby",
    ),
    "grca": (
        "Grand Canyon",
        "Arizona",
        "Start at Mather Point to see how shadows divide the canyon walls. At Desert View, look for the Colorado River below the Watchtower, built in 1932.",
        "NPS / M. Quinn",
    ),
    "zion": (
        "Zion Canyon",
        "Utah",
        "Look up at the Watchman near the South Entrance visitor center. Compare its triangular outline with the Towers of the Virgin from the Human History Museum.",
        "NPS / Shane Carte",
    ),
    "arch": (
        "Arches National Park",
        "Utah",
        "The park has more than 2,000 natural stone arches. Compare the open frame of North Window with the narrow sandstone fins near Sand Dune Arch.",
        "NPS Photo",
    ),
    "brca": (
        "Bryce Canyon",
        "Utah",
        "Start with a sunrise view of Bryce Amphitheater. Look for how the shadows separate the rock spires called hoodoos. Check road conditions before continuing along the high plateau.",
        "NPS / Peter Densmore",
    ),
    "jotr": (
        "Joshua Tree",
        "California",
        "The Mojave and Colorado deserts meet here. Compare the shapes of Joshua trees and boulders in daylight, then return to an open viewing area for the night sky.",
        "NPS / Samantha Laarman",
    ),
    "grte": (
        "Grand Teton",
        "Wyoming",
        "Frame the Teton Range across a lake, then try a second composition with the Moulton Barn in the foreground. In autumn, look for bands of yellow aspens below the peaks.",
        "NPS / Tobiason",
    ),
    "yell": (
        "Yellowstone Geysers",
        "Wyoming, Montana and Idaho",
        "Compare eruptions in the Upper Geyser Basin with the bands of color at Grand Prismatic Spring. Heat-loving microorganisms contribute to those colors. Save Lamar Valley for a separate wildlife outing.",
        "NPS / Jacob W. Frank",
    ),
}
LINKS = {row[0]: f"https://www.nps.gov/{code}/index.htm" for code, row in PARKS.items()}
NOTES = """Wander Notes is an independent travel guide to eight US national parks.
Which parks should I pair? For contrasting rock shapes, plan one day at Zion and a separate day at Bryce Canyon. For mountains and geothermal features, pair Grand Teton with Yellowstone. Allow extra time for travel between parks.
Where can I plan a visit? Start with https://www.nps.gov/planyourvisit/index.htm and check the individual park's alerts, road access, hours and permit requirements before departure.
Can I book here? Wander Notes does not take reservations. Follow the park's official directions for reservations and use https://www.recreation.gov/ where applicable. No itinerary guarantees access.
What should I photograph? Try a wide landscape followed by a close detail. Compare how the same rock formation changes in morning and evening light."""


def guide_pdf():
    doc = fitz.open()
    for i, (code, (title, state, body, credit)) in enumerate(PARKS.items()):
        if i % 2 == 0:
            page = doc.new_page(width=560, height=800)
            page.insert_text(
                (32, 35),
                f"WANDER NOTES    /    US NATIONAL PARKS                                      FIELD GUIDE     0{i//2+1}",
                fontsize=11,
            )
        y = 56 + (i % 2) * 365
        page.insert_image(
            (32, y, 528, y + 202), filename=str(PHOTOS / f"{code}.jpg"), keep_proportion=True
        )
        page.insert_text((32, y + 228), title, fontname="tiro", fontsize=23)
        page.insert_text((32, y + 247), f"{state}    /    Photo: {credit}", fontsize=10)
        page.insert_textbox((32, y + 260, 528, y + 327), body, fontsize=12)
        page.insert_text((32, y + 341), LINKS[title], fontsize=10, color=(0, 0.32, 0.35))
        page.insert_link(
            dict(
                kind=fitz.LINK_URI,
                uri=LINKS[title],
                **{"from": fitz.Rect(32, y + 328, 280, y + 346)},
            )
        )
    return doc.tobytes(deflate=True)


# Original NPS gallery image URLs, indexed by park code.
IMAGES = {
    "arch": "https://www.nps.gov/common/uploads/structured_data/3C79931C-1DD8-B71B-0BF201E3DB540D04.jpg?width=990&height=742&mode=crop&quality=90",
    "brca": "https://www.nps.gov/common/uploads/structured_data/61F08520-E14F-18F2-BF5F3D89482631BD.jpg?width=990&height=742&mode=crop&quality=90",
    "grca": "https://www.nps.gov/common/uploads/structured_data/6C7F2214-CE4D-E366-A283BE0F4E65F83B.jpg?width=990&height=742&mode=crop&quality=90",
    "grte": "https://www.nps.gov/common/uploads/structured_data/769E01AF-98C8-ECA3-7799030A09A7F685.jpg?width=990&height=742&mode=crop&quality=90",
    "jotr": "https://www.nps.gov/common/uploads/structured_data/94563175-E49B-7FC9-C054DDB9EB3B4217.jpg?width=990&height=742&mode=crop&quality=90",
    "yell": "https://www.nps.gov/common/uploads/structured_data/28B56C01-ABED-ED7B-FDC8E6D3FC843D09.jpg?width=990&height=742&mode=crop&quality=90",
    "yose": "https://www.nps.gov/common/uploads/structured_data/3C84CF74-1DD8-B71B-0B9C7FF83F7C68EB.jpg?width=990&height=742&mode=crop&quality=90",
    "zion": "https://www.nps.gov/common/uploads/structured_data/68BFC1AC-BF96-629F-89D261D78F181C64.jpg?width=990&height=742&mode=crop&quality=90",
}
