"""Build the reading script for a voice-sample session.

The first line is always the speaker's consent, so every voice model can be traced
back to a recording of its owner agreeing to it. The rest mixes narration about the
speaker's own projects, technical words, numbers and different moods, because the
clone copies whatever range of speech it hears.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

WORDS_PER_MINUTE = {"en": 140, "hi": 120, "mr": 120}  # calm reading pace, pauses included

CONSENT = {
    "en": (
        "My name is {name}. This is my own voice, and I agree that this recording "
        "from {date} may be used to build a voice model for my own videos."
    ),
    "hi": (
        "मेरा नाम {name} है। यह मेरी अपनी आवाज़ है, और मेरी अनुमति है कि आज {date} की "
        "इस रिकॉर्डिंग से मेरे वीडियो के लिए आवाज़ का मॉडल बनाया जाए।"
    ),
    "mr": (
        "माझं नाव {name} आहे. हा माझा स्वतःचा आवाज आहे, आणि आज {date} रोजीच्या या "
        "रेकॉर्डिंगमधून माझ्या व्हिडिओंसाठी आवाजाचं मॉडेल बनवायला माझी परवानगी आहे."
    ),
}

_NARRATION_EN = (
    "In this video, I'll show you how {p} works, from the first command to the final result.",
    "Let's start with the folder structure of {p}, because it tells you where everything lives.",
    "The main idea behind {p} is simple, but getting it right took a few attempts.",
    "When I started {p}, the first problem I hit was setting up the environment.",
    "Here you can see the entry point of {p}. Everything else is called from this file.",
    "Now let's run {p} and watch what happens on the screen.",
    "This is the part of {p} I'm most proud of, so let me slow down here.",
    "If you want to try {p} yourself, you only need Python and Docker installed.",
    "One thing I would change in {p} is how it handles errors at startup.",
    "The tests for {p} run automatically on every push to GitHub.",
    "So that was a quick tour of {p}. Thanks for watching, and see you in the next one.",
    "Before we look at the code of {p}, let me explain the problem it solves.",
    "As you can see, {p} reads the input, processes it, and saves the result.",
    "This function in {p} looks small, but almost every request passes through it.",
    "I built {p} because I needed it myself, and I couldn't find a simple tool for it.",
)

_TECHNICAL_EN = (
    "The orchestrator runs each stage inside a Docker container with the network disabled.",
    "We parse the code with tree-sitter and build a dependency graph.",
    "The backend exposes a REST API, and the frontend calls it with JSON requests.",
    "Every commit triggers a GitHub Actions workflow that runs the full test suite.",
    "The model was quantized to four bits so it can run on a small edge device.",
    "We store the results in a SQLite database and cache the slow queries.",
    "The CLI accepts a GitHub URL or a local folder as its only argument.",
    "If the build fails, the agent reads the error message and tries a different fix.",
    "The large language model writes the first draft, and I review it before publishing.",
    "Environment variables like the API key are read from a dot env file.",
    "The sandbox drops every Linux capability and runs as a non-root user.",
    "Asynchronous code lets the server handle many requests without blocking.",
    "The CAN bus carries fault codes from the vehicle's electronic control units.",
    "We use Playwright to record the browser, and FFmpeg to cut the video.",
    "Kubernetes restarts the container automatically when the health check fails.",
    "The neural network has three convolutional layers followed by a dense layer.",
    "Git keeps every version, so we can always roll back a bad change.",
    "The cache hit rate went up, and the average latency went down.",
    "Unit tests check one function; integration tests check that the parts work together.",
    "The tokenizer splits the text into tokens before the model reads it.",
)

_NUMBERS_EN = (
    "Python 3.12 is installed, and the server listens on port 8080.",
    "The video is 4 minutes and 35 seconds long, in 1080p at 30 frames per second.",
    "We reduced the memory use from 2.4 gigabytes to 640 megabytes.",
    "Version 1.0.3 was released on the 14th of March, 2027.",
    "The accuracy improved from 87.5 percent to 93.2 percent.",
    "It costs about 20 rupees per job, and one job takes around 6 minutes.",
    "Open localhost colon 3000 in your browser to see the app.",
    "The repository has 50 commits, 232 tests, and 4 contributors.",
)

_MOODS_EN = (
    "So why does this matter? Because nobody reads documentation they can't trust.",
    "And this is the cool part: it works even when the project has no README at all.",
    "Wait, that didn't work. Let's look at the error message together.",
    "Honestly, this bug took me two days to find, and the fix was a single line.",
    "Great, it worked on the first try. That almost never happens!",
    "Is it perfect? No. Is it useful? Absolutely.",
    "Let me be clear about one thing: this never publishes without your approval.",
    "Hmm, interesting. The test passed, but the output looks a little different.",
    "Okay, quick recap before we move on.",
    "Have you ever opened a project and had no idea where to start? I have.",
)

_STARTER = {
    "hi": (
        "इस वीडियो में हम देखेंगे कि {p} कैसे काम करता है।",
        "सबसे पहले हम {p} का फ़ोल्डर स्ट्रक्चर देखते हैं।",
        "अब हम {p} को चलाते हैं और देखते हैं कि स्क्रीन पर क्या होता है।",
        "यह फ़ंक्शन छोटा दिखता है, लेकिन लगभग हर रिक्वेस्ट इसी से होकर जाती है।",
        "हर कमिट पर GitHub पर सारे टेस्ट अपने आप चलते हैं।",
        "क्या यह परफ़ेक्ट है? नहीं। क्या यह काम का है? बिल्कुल!",
        "सर्वर पोर्ट 8080 पर चल रहा है, और Python का वर्ज़न 3.12 है।",
        "देखने के लिए धन्यवाद, अगले वीडियो में मिलते हैं।",
        "यह प्रोजेक्ट Docker के अंदर चलता है, ताकि आपके कंप्यूटर पर कोई असर न पड़े।",
        "सबसे पहले हम कोड पढ़ते हैं और समझते हैं कि कौन-सी फ़ाइल क्या करती है।",
        "अगर बिल्ड फ़ेल हो जाए, तो एरर मैसेज ध्यान से पढ़िए।",
        "यह फ़ंक्शन यूज़र का डेटा लेता है और उसे डेटाबेस में सेव करता है।",
        "API से हमें JSON में जवाब मिलता है।",
        "इस बग को ढूँढने में दो दिन लगे, और ठीक करने में सिर्फ़ एक लाइन।",
        "अब यह हिस्सा सबसे मज़ेदार है, ध्यान से देखिए।",
        "क्या आपने कभी सोचा है कि यह सब अंदर से कैसे काम करता है?",
        "मेमोरी का इस्तेमाल 2.4 जीबी से घटकर 640 एमबी हो गया।",
        "यह वीडियो चार मिनट पैंतीस सेकंड का है।",
        "हर बदलाव से पहले हम सारे टेस्ट चलाते हैं।",
        "चलिए, आगे बढ़ने से पहले एक छोटा-सा रीकैप कर लेते हैं।",
    ),
    "mr": (
        "या व्हिडिओमध्ये मी तुम्हाला दाखवणार आहे की {p} कसं काम करतं.",
        "सगळ्यात आधी आपण {p} ची फोल्डर रचना बघूया.",
        "आता आपण {p} चालवूया आणि स्क्रीनवर काय होतं ते बघूया.",
        "हे फंक्शन छोटं दिसतं, पण जवळजवळ प्रत्येक रिक्वेस्ट यातूनच जाते.",
        "प्रत्येक कमिटनंतर GitHub वर सगळ्या टेस्ट आपोआप चालतात.",
        "हे परफेक्ट आहे का? नाही. उपयोगी आहे का? नक्कीच!",
        "सर्व्हर पोर्ट 8080 वर चालू आहे, आणि Python चं व्हर्जन 3.12 आहे.",
        "बघितल्याबद्दल धन्यवाद, पुढच्या व्हिडिओत भेटू.",
        "हा प्रोजेक्ट Docker च्या आत चालतो, त्यामुळे तुमच्या कॉम्प्युटरवर काही परिणाम होत नाही.",
        "सगळ्यात आधी आपण कोड वाचतो आणि कोणती फाइल काय करते ते समजून घेतो.",
        "बिल्ड फेल झाला तर एरर मेसेज नीट वाचा.",
        "हे फंक्शन युजरचा डेटा घेतं आणि डेटाबेसमध्ये सेव्ह करतं.",
        "API कडून आपल्याला JSON मध्ये उत्तर मिळतं.",
        "हा बग शोधायला दोन दिवस लागले, आणि दुरुस्त करायला फक्त एक ओळ.",
        "आता हा भाग सगळ्यात मजेशीर आहे, नीट बघा.",
        "हे सगळं आतून कसं काम करतं, याचा कधी विचार केलाय का?",
        "मेमरीचा वापर 2.4 जीबीवरून 640 एमबीवर आला.",
        "हा व्हिडिओ चार मिनिटं पस्तीस सेकंदांचा आहे.",
        "प्रत्येक बदलाआधी आपण सगळ्या टेस्ट चालवतो.",
        "चला, पुढे जाण्याआधी एक छोटासा आढावा घेऊया.",
    ),
}


FREE_TALK_SECONDS = 60

_FREE_TALK = {
    "en": (
        "Speak freely, without reading: explain in your own words what {p} does and who "
        "it is for. Talk for about one minute.",
        "Speak freely: describe the hardest problem you solved in {p}. About one minute.",
        "Speak freely: walk through how you would install and run {p} for a friend.",
        "Speak freely: what would you add to {p} next, and why?",
    ),
    "hi": (
        "बिना पढ़े, अपने शब्दों में बताइए कि {p} क्या करता है। लगभग एक मिनट बोलिए।",
        "बिना पढ़े बताइए कि {p} बनाते समय सबसे मुश्किल समस्या क्या थी।",
    ),
    "mr": (
        "न वाचता, तुमच्या शब्दांत सांगा की {p} काय करतं. साधारण एक मिनिट बोला.",
        "न वाचता सांगा की {p} बनवताना सगळ्यात अवघड अडचण कोणती होती.",
    ),
}


_FREE_GENERAL = {
    "en": (
        "Speak freely: explain a topic you know well to someone who has never heard of it.",
        "Speak freely: describe how your normal day goes, from morning to night.",
        "Speak freely: tell the story of the first program or project you ever made.",
        "Speak freely: what is a tool or app you use every day, and what would you improve?",
        "Speak freely: explain how the internet gets a web page to your phone.",
        "Speak freely: give advice to a student starting to learn programming.",
        "Speak freely: describe a problem in your city that technology could help solve.",
        "Speak freely: talk about something you learned this month.",
    ),
    "hi": (
        "बिना पढ़े बताइए कि आपका आम दिन सुबह से रात तक कैसे बीतता है।",
        "बिना पढ़े बताइए कि आपने पहली बार कंप्यूटर या फ़ोन पर क्या बनाया था।",
        "बिना पढ़े किसी दोस्त को समझाइए कि इंटरनेट पर वेबसाइट कैसे खुलती है।",
        "बिना पढ़े किसी ऐसे विषय को समझाइए जो आप अच्छी तरह जानते हैं।",
        "बिना पढ़े बताइए कि इस महीने आपने क्या नया सीखा।",
    ),
    "mr": (
        "न वाचता सांगा की तुमचा रोजचा दिवस सकाळपासून रात्रीपर्यंत कसा जातो.",
        "न वाचता सांगा की तुम्ही पहिल्यांदा कॉम्प्युटर किंवा फोनवर काय बनवलं होतं.",
        "न वाचता एखाद्या मित्राला समजावून सांगा की इंटरनेटवर वेबसाइट कशी उघडते.",
        "न वाचता तुम्हाला चांगला माहीत असलेला एखादा विषय समजावून सांगा.",
        "न वाचता सांगा की या महिन्यात तुम्ही काय नवीन शिकलात.",
    ),
}


@dataclass(frozen=True)
class Line:
    id: int
    kind: str  # consent | narration | technical | numbers | mood | free_talk
    text: str
    seconds: float = 0.0  # expected speaking time

    def to_dict(self) -> dict:
        return asdict(self)


def _seconds(kind: str, text: str, lang: str) -> float:
    if kind == "free_talk":
        return FREE_TALK_SECONDS
    return round(60 * len(text.split()) / WORDS_PER_MINUTE[lang], 1)


def estimate_minutes(lines: list[Line], lang: str = "en") -> float:
    return sum(line.seconds for line in lines) / 60


def _all_lines(projects: list[str], lang: str) -> list[tuple[str, str]]:
    """Every (kind, text) the bank can offer, interleaved so any prefix is balanced."""
    free = [f.format(p=p) for f in _FREE_TALK[lang] for p in projects] + list(_FREE_GENERAL[lang])
    if lang == "en":
        narration = [t.format(p=p) for t in _NARRATION_EN for p in projects[:3]]
        pools = [
            ("narration", narration),
            ("technical", list(_TECHNICAL_EN)),
            ("numbers", list(_NUMBERS_EN)),
            ("mood", list(_MOODS_EN)),
        ]
    else:
        pools = [("narration", [t.format(p=projects[i % len(projects)])
                                for i, t in enumerate(_STARTER[lang])])]
    out: list[tuple[str, str]] = []
    while any(pool for _, pool in pools) or free:
        for kind, pool in pools:
            if pool:
                out.append((kind, pool.pop(0)))
        # roughly one free-talk prompt for every two minutes of reading
        if free and (len(out) % 8 == 0 or not any(pool for _, pool in pools)):
            out.append(("free_talk", free.pop(0)))
    return out


def build_script(
    name: str,
    date: str,
    projects: list[str] | None = None,
    minutes: float = 10.0,
    lang: str = "en",
    part: int = 1,
) -> list[Line]:
    """Return the lines to read, consent first, for about ``minutes`` of speech.

    ``part`` lets one speaker record several sessions without repeating lines:
    part 2 starts where part 1's time ran out. When the bank runs out the script is
    shorter than asked; ``estimate_minutes`` says how long it really is.
    """
    if lang not in CONSENT:
        raise ValueError(f"language must be one of {sorted(CONSENT)}, got {lang!r}")
    if not name.strip():
        raise ValueError("the speaker's name is needed for the consent line")
    if part < 1:
        raise ValueError("part starts at 1")
    projects = [p.strip() for p in (projects or []) if p.strip()] or ["my project"]

    consent = CONSENT[lang].format(name=name.strip(), date=date)
    lines = [Line(1, "consent", consent, _seconds("consent", consent, lang))]
    budget = minutes * 60
    start, stop = budget * (part - 1), budget * part
    spent = 0.0
    for kind, text in _all_lines(projects, lang):
        seconds = _seconds(kind, text, lang)
        if start <= spent < stop:
            lines.append(Line(len(lines) + 1, kind, text, seconds))
        spent += seconds
        if spent >= stop:
            break
    return lines


def render_markdown(lines: list[Line], name: str, lang: str = "en") -> str:
    """The page the speaker reads from, with the recording rules in plain words."""
    out = [
        f"# Voice samples for {name}",
        "",
        f"About {estimate_minutes(lines, lang):.0f} minutes of reading, {len(lines)} lines.",
        "",
        "**Before you start**",
        "- Sit in the quietest corner you have. Soft things around you (bed, clothes,",
        "  curtains) help more than an expensive mic.",
        "- Keep the phone or mic about one hand-span (15-20 cm) from your mouth.",
        "- Read in your normal voice, the way you would explain it to a friend.",
        "- Save one file per take (1-2 minutes each) as WAV if your recorder allows it.",
        "- Made a mistake? Pause, then read the sentence again. Don't stop recording.",
        "- 'Just talk' lines have no script: speak in your own words for about a minute.",
        "  You can do these even if reading is hard for you.",
        "- After each take run `showcase voice check <file>`: it tells you if it is usable.",
        "",
        "**Line 1 must be read first: it records your consent.**",
        "",
    ]
    for line in lines:
        tag = {"consent": " *(consent)*", "free_talk": " *(no script - just talk)*"}.get(
            line.kind, "")
        out.append(f"{line.id}. {line.text}{tag}")
    return "\n".join(out) + "\n"
