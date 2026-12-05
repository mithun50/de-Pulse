"""Narration and scene list for the de-Pulse demo video.

Every number below was produced by a dry run with the same secret key the recording uses
(DEMO_KEY), so the narration matches the screen. Slide scenes use the exported pitch deck
(media/slides/slideNN.png); demo scenes are real browser actions in tools/video/record.py.
Plain ASCII, no dashes in prose.
"""

DEMO_KEY = "hackbites-2026-demo"
VOICE = "en-IN-NeerjaExpressiveNeural"
RATE = "+4%"

# (scene id, kind, slide number or None, narration)
SCENES = [
    ("s01", "slide", 1,
     "Hello! We are Team Mernimal, and this is de-Pulse, built for HackBites 4.0 at GAT Bengaluru. "
     "Our idea is simple: share health data, never the patient. de-Pulse removes personal details "
     "from India's multilingual hospital records, completely offline."),
    ("s02", "slide", 2,
     "Indian health records keep leaking. After the 2023 ICMR leak, the personal data of 81.5 crore "
     "Indians was allegedly put on sale. The 2022 AIIMS Delhi ransomware attack potentially exposed "
     "about 4 crore patient records. And under the DPDP law, failing to protect personal data can cost "
     "up to 250 crore rupees. So hospitals stop sharing, even though research and public health need this data."),
    ("s03", "slide", 3,
     "Today, hospitals choose between risk and silence. de-Pulse adds one step inside the hospital, "
     "and every step after it becomes safe."),
    ("s04", "slide", 4,
     "This fits squarely in the Health theme. Researchers get real, de-identified records. Hospitals can "
     "share without legal risk. And patients can trust digital health, because no name, phone number or ID "
     "leaves the hospital."),
    ("s05", "slide", 5,
     "Why is find and delete not enough? Records mix English, Hindi and Hinglish. They arrive as CSV, nested "
     "JSON, FHIR bundles and free text notes. The same patient must get the same code in every file. And "
     "hidden clues, like age, PIN code and a rare diagnosis together, can still point to one person."),
    ("s06", "slide", 6,
     "Our answer is one offline pipeline with five passes. Ingest checks every file. Detect finds personal "
     "details across languages. Link gives each patient one secret keyed code. Transform shifts dates, turns "
     "ages into ranges, and generalises places and rare diagnoses. And a leak gate scans every output again "
     "before it is written."),
    ("s07", "slide", 7,
     "Here is how a record moves. Pass one reads and detects. Then patients are linked, and a privacy plan is "
     "made for each of them. Pass two rewrites every file in its original format. If the leak gate finds "
     "anything, the file goes to an encrypted quarantine instead of the release."),
    ("s08", "slide", 8,
     "Compared with regex scrubbers and cloud AI redaction, de-Pulse handles many languages, keeps the data "
     "inside the hospital, gives the same patient the same code, blocks age and PIN code re-identification, "
     "and runs on a basic CPU."),
    ("s09", "slide", 9,
     "We planned the build in six blocks across 24 hours: ingest, detect, link, transform, then the leak gate "
     "with a web console, and finally testing and the pitch. Now let's see it working. Everything you will "
     "see next is a real recording, on made-up data."),

    ("d01", "demo", None,
     "We start the console with one command. It prints a private link with a random token. Only someone "
     "holding this link can use the console, and it listens on this computer only."),
    ("d02", "demo", None,
     "If someone opens the console without the link, it stays locked. Now we open the real link."),
    ("d03", "demo", None,
     "This is the start page. We pick the sample data: 200 made-up files from four hospitals. They come with "
     "the right answers, so the result can be scored. Next, the secret key. It decides every patient code and "
     "every date shift, and it is never saved. You can also press Make one, to generate a strong key."),
    ("d04", "demo", None,
     "We press Start. The console shows each real step as it happens: reading the files, finding personal "
     "details, matching patients, planning protection and writing the clean files. For the sample data, it "
     "then checks the answers and runs a test attack."),
    ("d05", "demo", None,
     "Done in a few seconds. 192 of 200 files were cleaned, and 8 were held back. 50 patients were found, each "
     "with one code, and 3,559 personal details were removed. The check passed: zero of 3,230 personal details "
     "are left, and 97.7 percent of medical values are kept exactly."),
    ("d06", "demo", None,
     "Names, hospital IDs and phone numbers were removed most often. On the right, each held back file has a "
     "plain reason, for example a PDF or image, or text that could not be read safely. Those files stay locked "
     "on this computer."),
    ("d07", "demo", None,
     "In Files, we can search and filter. Let's open a discharge summary. On the left is the original, which "
     "stays in the hospital. On the right is the clean version. The name, hospital ID, address, phone number and "
     "birth date are replaced. Dates move by a secret number of days for this patient, the age becomes a range, "
     "and the doctor and the diagnosis stay as they were."),
    ("d08", "demo", None,
     "In Patients, every code shows where it appears. This patient is in 13 files and 36 records, always under "
     "one code. Records that could not be matched with confidence get no code, because a missing match is safer "
     "than a wrong one."),
    ("d09", "demo", None,
     "The privacy check uses the answer key. No personal details are left, none of the four hidden test markers "
     "survived, and patient matching is one hundred percent correct."),
    ("d10", "demo", None,
     "Then a test attacker, holding a voter list and a few known facts, tries five attacks. On the original "
     "files, most of them succeed. After de-Pulse, the overall risk drops to about five percent."),
    ("d11", "demo", None,
     "Now our own files: a ZIP with five made-up records, including a Hindi nursing note and a scanned PDF. "
     "We use the same secret key, and start."),
    ("d12", "demo", None,
     "Four files are cleaned. The PDF is held back, because scans cannot be cleaned yet. In the Hindi note, "
     "the names and the phone number are replaced, in Devanagari and in Hinglish. One common middle name is "
     "still left, a known issue we are fixing."),
    ("d13", "demo", None,
     "And Meena, our made-up patient, has one code across the table, the discharge summary, the Hindi note "
     "and the lab results."),
    ("d14", "demo", None,
     "After review, Delete originals removes the uploaded copy from this computer, including the original file "
     "names, and keeps only the clean results. Download clean files gives a ZIP with the clean files, the report "
     "and the patient codes. Held back files are never included."),
    ("d15", "demo", None,
     "The privacy policy page shows every rule in plain words, read live from the settings file: dates shift "
     "by 30 to 365 days, ages become ranges, places are made less exact, and only the first three digits of "
     "a PIN code are kept."),
    ("d16", "demo", None,
     "On security: cleaning runs offline with the network blocked, the key is never stored, and unsafe files "
     "are encrypted. The console adds a private link, a host check against DNS rebinding, and protection "
     "against cross site requests."),

    ("s10", "slide", 10,
     "Who does this help? Patients keep their identity safe. Hospitals can share for research and stay on the "
     "right side of the DPDP law. Researchers get more real Indian data, and public health gets safer data for "
     "disease tracking."),
    ("s11", "slide", 11,
     "The stack is simple: Python, the cryptography library, PyYAML and pytest, with no AI model and only open "
     "source libraries. More than 370 automated tests and a leak gate check every change."),
    ("s12", "slide", 12,
     "de-Pulse. Share health data, never the patient. Thank you, from Team Mernimal: Mithun, Yashas, Sujay "
     "and Rohith."),
]
