"""Curated, bilingual (EN/BN/Banglish) local reference knowledge corpus.

Distinct from verified marketplace policies (`source_type="verified_policy"`).
Every document here carries `source_type="local_reference"` so callers and users
always know answers come from a fixed offline reference base — not live web
search, not real-time database records, and not a generative LLM.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ReferenceDocument:
    doc_id: str
    title: str
    category: str
    keywords: tuple[str, ...]
    phrases: tuple[str, ...]
    content_en: str
    content_bn: str
    content_banglish: str
    details_en: str = ""
    details_bn: str = ""
    details_banglish: str = ""
    source: str = "NexHaat Offline Reference Knowledge Base"
    source_type: str = "local_reference"
    updated_at: str = "2026-12-25"
    trusted: bool = True


REFERENCE_DOCUMENTS: tuple[ReferenceDocument, ...] = (
    # --- Geography & Bangladesh ---
    ReferenceDocument(
        doc_id="ref-bangladesh",
        title="Bangladesh",
        category="geography",
        keywords=("bangladesh", "বাংলাদেশ", "country", "dhaka", "capital", "taka", "bengali", "bangla", "পদ্মা"),
        phrases=("what is bangladesh", "about bangladesh", "tell me about bangladesh", "bangladesh ki", "বাংলাদেশ কী", "বাংলাদেশ সম্পর্কে"),
        content_en=(
            "Bangladesh is a sovereign country in South Asia on the fertile delta of the Ganges (Padma), "
            "Brahmaputra (Jamuna), and Meghna rivers. Its capital is Dhaka, its official language is Bengali (Bangla), "
            "and its currency is the Bangladeshi Taka (BDT / ৳)."
        ),
        content_bn=(
            "বাংলাদেশ দক্ষিণ এশিয়ার একটি স্বাধীন রাষ্ট্র, যা পদ্মা, যমুনা ও মেঘনা নদীর উর্বর ব-দ্বীপে অবস্থিত। "
            "এর রাজধানী ঢাকা, রাষ্ট্রভাষা বাংলা এবং মুদ্রা বাংলাদেশি টাকা (BDT / ৳)।"
        ),
        content_banglish=(
            "Bangladesh South Asia-r ekti shadhin desh, ja Padma, Jamuna o Meghna nodir b-dwip e obosthito. "
            "Er rajdhani Dhaka, vasha Bangla ebong mudra Taka (BDT / ৳)."
        ),
        details_en=(
            "Key facts: Independence was achieved in 1971; major cities include Dhaka, Chattogram, Khulna, "
            "Rajshahi, Sylhet, Barishal, Rangpur, and Mymensingh. Notable landmarks include the Sundarbans "
            "mangrove forest and Cox's Bazar sea beach."
        ),
        details_bn=(
            "গুরুত্বপূর্ণ তথ্য: ১৯৭১ সালে স্বাধীনতা অর্জন করে। প্রধান শহরগুলোর মধ্যে ঢাকা, চট্টগ্রাম, খুলনা, রাজশাহী, "
            "সিলেট, বরিশাল, রংপুর ও ময়মনসিংহ উল্লেখযোগ্য। সুন্দরবন ও কক্সবাজার সমুদ্রসৈকত বিশ্বখ্যাত।"
        ),
        details_banglish=(
            "Mul tothyo: 1971 shale shadhinota orjon kore. Prodhan shohor Dhaka, Chattogram, Khulna, Rajshahi, "
            "Sylhet, Barishal, Rangpur o Mymensingh. Sundarbans o Cox's Bazar bishwokhyato."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-dhaka",
        title="Dhaka",
        category="geography",
        keywords=("dhaka", "ঢাকা", "capital of bangladesh", "buriganga", "বুড়িগঙ্গা"),
        phrases=("capital of bangladesh", "what is dhaka", "about dhaka", "bangladesher rajdhani", "বাংলাদেশের রাজধানী"),
        content_en=(
            "Dhaka is the capital and largest city of Bangladesh, located along the Buriganga River in central "
            "Bangladesh. It is the country's major economic, educational, cultural, and e-commerce hub."
        ),
        content_bn=(
            "ঢাকা বাংলাদেশের রাজধানী ও বৃহত্তম শহর, যা বুড়িগঙ্গা নদীর তীরে অবস্থিত। "
            "এটি দেশের প্রধান অর্থনৈতিক, শিক্ষা, সাংস্কৃতিক ও বাণিজ্যিক কেন্দ্র।"
        ),
        content_banglish=(
            "Dhaka Bangladesher rajdhani o sobcheye boro shohor, Buriganga nodir tire obosthito. "
            "Eta desher mul orthonoitik o banijjik kendro."
        ),
        details_en="Major areas include Old Dhaka, Motijheel, Dhanmondi, Gulshan, Banani, Mirpur, and Uttara.",
        details_bn="প্রধান এলাকাগুলোর মধ্যে পুরান ঢাকা, মতিঝিল, ধানমন্ডি, গুলশান, বনানী, মিরপুর ও উত্তরা উল্লেখযোগ্য।",
        details_banglish="Prodhan elaka: Old Dhaka, Motijheel, Dhanmondi, Gulshan, Banani, Mirpur, Uttara.",
    ),
    ReferenceDocument(
        doc_id="ref-sundarbans",
        title="Sundarbans",
        category="geography",
        keywords=("sundarbans", "sundarban", "সুন্দরবন", "mangrove", "royal bengal tiger", "tiger"),
        phrases=("what is the sundarbans", "about sundarbans", "sundarban ki", "সুন্দরবন কী"),
        content_en=(
            "The Sundarbans is the world's largest mangrove forest, spanning southwestern Bangladesh and "
            "eastern India. It is a UNESCO World Heritage Site and home to the Royal Bengal Tiger and diverse wildlife."
        ),
        content_bn=(
            "সুন্দরবন বিশ্বের বৃহত্তম ম্যানগ্রোভ বন, যা বাংলাদেশের দক্ষিণ-পশ্চিম অংশ ও ভারতের পূর্ব অংশে বিস্তৃত। "
            "এটি ইউনেস্কোর বিশ্ব ঐতিহ্যবাহী স্থান এবং রয়েল বেঙ্গল টাইগারের আবাসস্থল।"
        ),
        content_banglish=(
            "Sundarbans bishwer brihottom mangrove bon, Bangladesh o India-r dokkhin-poshcim ongsho jure obosthito. "
            "Eta UNESCO World Heritage Site ebong Royal Bengal Tiger-er bashbhumi."
        ),
        details_en="It also protects coastal Bangladesh by acting as a natural barrier against cyclones and storm surges.",
        details_bn="এটি ঘূর্ণিঝড় ও জলোচ্ছ্বাস থেকে বাংলাদেশের উপকূলকে প্রাকৃতিক ঢাল হিসেবে রক্ষা করে।",
        details_banglish="Eta ghurnijhor theke upokulke prakritik vabe rokkha kore.",
    ),
    ReferenceDocument(
        doc_id="ref-chattogram",
        title="Chattogram",
        category="geography",
        keywords=("chattogram", "chittagong", "চট্টগ্রাম", "seaport", "port city"),
        phrases=("what is chattogram", "about chattogram", "about chittagong"),
        content_en=(
            "Chattogram (formerly Chittagong) is Bangladesh's second-largest city and principal seaport, "
            "situated in southeastern Bangladesh beside the Karnaphuli River and the Bay of Bengal."
        ),
        content_bn=(
            "চট্টগ্রাম বাংলাদেশের দ্বিতীয় বৃহত্তম শহর এবং প্রধান সমুদ্রবন্দর, যা কর্ণফুলী নদী ও বঙ্গোপসাগরের তীরে অবস্থিত।"
        ),
        content_banglish=(
            "Chattogram Bangladesher ditiyo boro shohor o prodhan somudrobondor, Karnaphuli nodi o Bay of Bengal-er pashe."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-sylhet",
        title="Sylhet",
        category="geography",
        keywords=("sylhet", "সিলেট", "tea garden", "jaflong", "ratargul"),
        phrases=("what is sylhet", "about sylhet", "tell me about sylhet"),
        content_en=(
            "Sylhet is a northeastern division and city of Bangladesh known for lush tea gardens, rivers, "
            "and natural landmarks such as Jaflong, Ratargul Swamp Forest, and Sreemangal (nearby)."
        ),
        content_bn=(
            "সিলেট বাংলাদেশের উত্তর-পূর্বাঞ্চলের একটি বিভাগ ও শহর, যা চা-বাগান, নদী এবং জাফলং ও রাতারগুলের মতো "
            "প্রাকৃতিক সৌন্দর্যের জন্য পরিচিত।"
        ),
        content_banglish=(
            "Sylhet Bangladesher uttor-purber ekti shohor o bibhag, cha-bagan, Jaflong o Ratargul-er jonno porichito."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-coxs-bazar",
        title="Cox's Bazar",
        category="geography",
        keywords=("cox", "coxs bazar", "cox's bazar", "কক্সবাজার", "sea beach", "beach"),
        phrases=("what is cox's bazar", "longest sea beach", "about cox's bazar"),
        content_en=(
            "Cox's Bazar in southeastern Bangladesh is famous for having one of the longest natural unbroken "
            "sandy sea beaches in the world, stretching along the Bay of Bengal."
        ),
        content_bn=(
            "কক্সবাজার বাংলাদেশের দক্ষিণ-পূর্বে অবস্থিত এবং বিশ্বের অন্যতম দীর্ঘ প্রাকৃতিক সমুদ্রসৈকতের জন্য বিখ্যাত।"
        ),
        content_banglish=(
            "Cox's Bazar Bangladesher dokkhin-purbe obosthito ebong bishwer onyotomo dirgho prakritik sea beach-er jonno bikhyato."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-asia-capitals",
        title="Major Countries & Capitals",
        category="geography",
        keywords=("japan", "tokyo", "india", "delhi", "new delhi", "nepal", "kathmandu", "pakistan", "islamabad", "china", "beijing", "uk", "london", "usa", "washington", "france", "paris", "capital", "রাজধানী"),
        phrases=("capital of japan", "capital of india", "capital of nepal", "capital of france", "capital of uk", "capital of usa", "capital of china", "capital of pakistan"),
        content_en=(
            "Common country capitals: Bangladesh → Dhaka, India → New Delhi, Nepal → Kathmandu, "
            "Pakistan → Islamabad, China → Beijing, Japan → Tokyo, United Kingdom → London, "
            "France → Paris, United States → Washington, D.C."
        ),
        content_bn=(
            "প্রধান কয়েকটি দেশের রাজধানী: বাংলাদেশ → ঢাকা, ভারত → নয়াদিল্লি, নেপাল → কাঠমান্ডু, "
            "পাকিস্তান → ইসলামাবাদ, চীন → বেইজিং, জাপান → টোকিও, যুক্তরাজ্য → লন্ডন, ফ্রান্স → প্যারিস, যুক্তরাষ্ট্র → ওয়াশিংটন ডি.সি.।"
        ),
        content_banglish=(
            "Koyekti desher rajdhani: Bangladesh → Dhaka, India → New Delhi, Nepal → Kathmandu, "
            "Pakistan → Islamabad, China → Beijing, Japan → Tokyo, UK → London, France → Paris, USA → Washington, D.C."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-earth-continents-oceans",
        title="Earth, Continents & Oceans",
        category="geography",
        keywords=("earth", "continent", "continents", "ocean", "oceans", "pacific", "atlantic", "indian ocean", "পৃথিবী", "মহাদেশ", "মহাসাগর"),
        phrases=("how many continents", "how many oceans", "largest ocean", "about earth"),
        content_en=(
            "Earth has 7 continents (Asia, Africa, North America, South America, Antarctica, Europe, Australia) "
            "and 5 major oceans (Pacific, Atlantic, Indian, Southern, Arctic). The Pacific Ocean is the largest, "
            "and Asia is the largest continent."
        ),
        content_bn=(
            "পৃথিবীতে ৭টি মহাদেশ (এশিয়া, আফ্রিকা, উত্তর আমেরিকা, দক্ষিণ আমেরিকা, অ্যান্টার্কটিকা, ইউরোপ, অস্ট্রেলিয়া) "
            "এবং ৫টি প্রধান মহাসাগর (প্রশান্ত, আটলান্টিক, ভারত, দক্ষিণ ও উত্তর মহাসাগর) রয়েছে। সবচেয়ে বড় মহাসাগর প্রশান্ত এবং সবচেয়ে বড় মহাদেশ এশিয়া।"
        ),
        content_banglish=(
            "Prithibite 7-ti mohadesh (Asia, Africa, North America, South America, Antarctica, Europe, Australia) "
            "o 5-ti mohasagor (Pacific, Atlantic, Indian, Southern, Arctic). Sobcheye boro mohasagor Pacific o mohadesh Asia."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-bangladesh-rivers",
        title="Major Rivers of Bangladesh",
        category="geography",
        keywords=("river", "rivers", "padma", "jamuna", "meghna", "brahmaputra", "ganges", "নদী", "পদ্মা", "যমুনা", "মেঘনা"),
        phrases=("rivers of bangladesh", "major rivers", "bangladesher nodi"),
        content_en=(
            "Bangladesh's three major river systems are the Padma (Ganges), Jamuna (Brahmaputra), and Meghna. "
            "They converge in central-southern Bangladesh and flow into the Bay of Bengal, creating one of the "
            "world's most fertile deltas."
        ),
        content_bn=(
            "বাংলাদেশের প্রধান তিনটি নদী হলো পদ্মা, যমুনা ও মেঘনা। এগুলো দেশের মধ্য-দক্ষিণাঞ্চলে মিলিত হয়ে "
            "বঙ্গোপসাগরে পড়েছে এবং বিশ্বের অন্যতম উর্বর ব-দ্বীপ সৃষ্টি করেছে।"
        ),
        content_banglish=(
            "Bangladesher prodhan tinti nodi holo Padma, Jamuna o Meghna. Egulo Bay of Bengal-e mishe bishwer onyotomo urbor delta toiri koreche."
        ),
    ),
    # --- Science & Nature ---
    ReferenceDocument(
        doc_id="ref-sky-blue",
        title="Why Is the Sky Blue?",
        category="science",
        keywords=("sky", "blue", "rayleigh", "scattering", "atmosphere", "sunlight", "আকাশ", "নীল", "কেন"),
        phrases=("why is the sky blue", "why sky is blue", "akash nil keno", "আকাশ নীল কেন", "sky color"),
        content_en=(
            "The sky looks blue because of Rayleigh scattering. Sunlight contains all colors of light, "
            "and when it enters Earth's atmosphere, gas molecules scatter shorter blue wavelengths much more "
            "strongly in every direction than longer red wavelengths."
        ),
        content_bn=(
            "রেইলি বিচ্ছুরণ (Rayleigh scattering)-এর কারণে আকাশ নীল দেখায়। সূর্যের আলোতে সব রঙের আলো থাকে; "
            "পৃথিবীর বায়ুমণ্ডলে প্রবেশ করলে গ্যাসীয় অণুগুলো লাল রঙের চেয়ে কম তরঙ্গদৈর্ঘ্যের নীল আলোকে সব দিকে অনেক বেশি ছড়িয়ে দেয়।"
        ),
        content_banglish=(
            "Rayleigh scattering-er karone akash nil dekhay. Surjer alor moddhe shob rong thake; "
            "bayumondoler onu-gulo lal alor cheye kom torongodoirgher nil aloke shob dike beshi choriye dey."
        ),
        details_en=(
            "At sunrise and sunset, sunlight travels a much longer path through the atmosphere. Most blue light "
            "scatters away before reaching your eyes, leaving warmer red and orange colors."
        ),
        details_bn=(
            "সূর্যোদয় ও সূর্যাস্তের সময় আলো বায়ুমণ্ডলের ভেতর দিয়ে দীর্ঘ পথ অতিক্রম করে। ফলে নীল আলোর বেশিরভাগ আগেই "
            "বিচ্ছুরিত হয়ে যায় এবং আমরা লাল বা কমলা আকাশ দেখি।"
        ),
        details_banglish=(
            "Surjodoy o surjaster somoy alo onek beshi poth jay, tai nil alo agei choriye jay ebong akash lal ba komola dekhay."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-photosynthesis",
        title="Photosynthesis",
        category="science",
        keywords=("photosynthesis", "plant", "plants", "chlorophyll", "oxygen", "সালোকসংশ্লেষণ", "গাছ"),
        phrases=("what is photosynthesis", "how do plants make food", "saloksongshleshon ki"),
        content_en=(
            "Photosynthesis is the process by which green plants, algae, and some bacteria convert sunlight, "
            "water (H2O), and carbon dioxide (CO2) into glucose (food) and release oxygen (O2), using chlorophyll."
        ),
        content_bn=(
            "সালোকসংশ্লেষণ হলো এমন একটি প্রক্রিয়া যার মাধ্যমে সবুজ উদ্ভিদ সূর্যের আলো, পানি ও কার্বন ডাই-অক্সাইড "
            "ব্যবহার করে ক্লোরোফিলের সাহায্যে গ্লুকোজ (খাদ্য) তৈরি করে এবং অক্সিজেন ত্যাগ করে।"
        ),
        content_banglish=(
            "Photosynthesis holo emon prokriya jar madhyome sobuj gach surjer alo, pani o CO2 diye khabar (glucose) toiri kore ebong oxygen chare."
        ),
        details_en="Simplified equation: 6 CO2 + 6 H2O + light energy → C6H12O6 (glucose) + 6 O2.",
        details_bn="সরল সমীকরণ: 6 CO2 + 6 H2O + আলো → C6H12O6 + 6 O2।",
        details_banglish="Shomikoron: 6 CO2 + 6 H2O + alo → C6H12O6 + 6 O2.",
    ),
    ReferenceDocument(
        doc_id="ref-gravity",
        title="Gravity",
        category="science",
        keywords=("gravity", "gravitation", "newton", "weight", "mass", "মহাকর্ষ", "অভিকর্ষ"),
        phrases=("what is gravity", "why do things fall", "gravity ki"),
        content_en=(
            "Gravity is the attractive force between objects that have mass. On Earth, gravity pulls objects "
            "toward the planet's center (accelerating them at about 9.8 m/s²), keeps the atmosphere in place, "
            "and holds the Moon and planets in orbit."
        ),
        content_bn=(
            "মহাকর্ষ হলো ভরযুক্ত যেকোনো দুটি বস্তুর মধ্যকার আকর্ষণ বল। পৃথিবীতে অভিকর্ষ বল বস্তুকে কেন্দ্রের দিকে টানে "
            "(প্রায় 9.8 m/s² ত্বরণে), বায়ুমণ্ডলকে ধরে রাখে এবং চাঁদ ও গ্রহগুলোকে কক্ষপথে রাখে।"
        ),
        content_banglish=(
            "Gravity holo bhorjukto dui bostur moddher akorshon bol. Prithibite eta shob kichuke kendrer dike tane (9.8 m/s²) ebong chand-grohoke kokkhopothe rakhe."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-water-cycle",
        title="Water Cycle & Rain",
        category="science",
        keywords=("water cycle", "rain", "evaporation", "condensation", "cloud", "clouds", "বৃষ্টি", "মেঘ", "পানি চক্র"),
        phrases=("how does rain form", "what is the water cycle", "why does it rain", "brishti kivabe hoy", "বৃষ্টি কীভাবে হয়"),
        content_en=(
            "Rain forms through the water cycle: sunlight heats water so it evaporates into vapor, rises and cools "
            "to condense into clouds around tiny particles, and when droplets grow too heavy, they fall back as "
            "precipitation (rain)."
        ),
        content_bn=(
            "পানি চক্রের মাধ্যমে বৃষ্টি হয়: সূর্যের তাপে পানি বাষ্প হয়ে উপরে ওঠে, ঠান্ডা হয়ে ঘনীভূত হয়ে মেঘ তৈরি করে "
            "এবং পানির কণাগুলো ভারী হয়ে বৃষ্টি হিসেবে নিচে ঝরে পড়ে।"
        ),
        content_banglish=(
            "Water cycle-er madhyome brishti hoy: surjer tape pani bashpo hoye upore uthe, thanda hoye megh toiri kore, tarpor bhari hoye brishti hoye pore."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-climate-change",
        title="Climate Change & Global Warming",
        category="science",
        keywords=("climate change", "global warming", "greenhouse", "co2", "carbon", "জলবায়ু পরিবর্তন", "উষ্ণায়ন"),
        phrases=("what is climate change", "what is global warming", "why is earth getting warmer"),
        content_en=(
            "Climate change refers to long-term shifts in Earth's temperatures and weather patterns, largely driven "
            "today by greenhouse gas emissions (like CO2 and methane) from burning fossil fuels. Effects include "
            "rising sea levels, stronger heatwaves, and more extreme storms."
        ),
        content_bn=(
            "জলবায়ু পরিবর্তন হলো পৃথিবীর তাপমাত্রা ও আবহাওয়ার দীর্ঘমেয়াদী পরিবর্তন, যা প্রধানত জীবাশ্ম জ্বালানি "
            "পোড়ানোর ফলে নিঃসৃত গ্রিনহাউস গ্যাসের (যেমন CO2) কারণে ঘটছে। এর ফলে সমুদ্রপৃষ্ঠের উচ্চতা বৃদ্ধি ও "
            "চরম আবহাওয়ার ঝুঁকি বাড়ছে।"
        ),
        content_banglish=(
            "Climate change holo prithibir tapmatra o abohawar dirghomeyadi poriborton, muloto CO2 o greenhouse gas-er karone. "
            "Er fole somudrer ucchota o ghurnijhor barche."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-solar-system",
        title="Solar System & Seasons",
        category="science",
        keywords=("solar system", "planet", "planets", "sun", "moon", "mars", "jupiter", "season", "seasons", "সৌরজগৎ", "গ্রহ", "ঋতু"),
        phrases=("what is the solar system", "how many planets", "why do we have seasons"),
        content_en=(
            "The Solar System consists of the Sun and 8 planets orbiting it: Mercury, Venus, Earth, Mars, Jupiter, "
            "Saturn, Uranus, and Neptune. Earth's seasons happen because its axis is tilted (about 23.5°), not "
            "because it is closer or farther from the Sun."
        ),
        content_bn=(
            "সৌরজগৎ সূর্য এবং এর চারপাশে ঘূর্ণায়মান ৮টি গ্রহ নিয়ে গঠিত: বুধ, শুক্র, পৃথিবী, মঙ্গল, বৃহস্পতি, শনি, ইউরেনাস ও নেপচুন। "
            "পৃথিবীর অক্ষ প্রায় ২৩.৫° হেলে থাকার কারণে ঋতু পরিবর্তন হয়।"
        ),
        content_banglish=(
            "Solar system Surjo o 8-ti groho niye gothito: Mercury, Venus, Earth, Mars, Jupiter, Saturn, Uranus, Neptune. "
            "Prithibir okkho 23.5 degree hele thakar karone ritu poriborton hoy."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-rainbow",
        title="Rainbows",
        category="science",
        keywords=("rainbow", "rainbows", "spectrum", "refraction", "রংধনু", "রামধনু"),
        phrases=("how are rainbows formed", "why is there a rainbow", "what causes a rainbow"),
        content_en=(
            "A rainbow forms when sunlight enters falling raindrops, refracts (bends), reflects off the inside "
            "back of the droplet, and disperses into seven visible colors: red, orange, yellow, green, blue, "
            "indigo, and violet."
        ),
        content_bn=(
            "সূর্যের আলো বৃষ্টির ফোঁটায় প্রবেশ করে প্রতিসরিত ও প্রতিফলিত হয়ে সাতটি রঙে বিভক্ত হলে রংধনু সৃষ্টি হয়: "
            "বেগুনি, নীল, আকাশি, সবুজ, হলুদ, কমলা ও লাল।"
        ),
        content_banglish=(
            "Surjer alo brishtir fotay bend o reflect hoye 7-ti ronge bhag hole rongdhonu toiri hoy."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-electricity",
        title="Electricity Basics",
        category="science",
        keywords=("electricity", "electric", "current", "voltage", "circuit", "battery", "বিদ্যুৎ", "ভোল্টেজ"),
        phrases=("what is electricity", "how does electricity work", "voltage vs current"),
        content_en=(
            "Electricity is the flow of electric charge (usually electrons) through a conductor. Voltage (V) is "
            "the electrical pressure pushing charge, Current (A) is the flow rate, and Resistance (Ω) opposes that flow "
            "(Ohm's Law: V = I × R)."
        ),
        content_bn=(
            "বিদ্যুৎ হলো পরিবাহীর মধ্য দিয়ে বৈদ্যুতিক চার্জের (সাধারণত ইলেকট্রন) প্রবাহ। ভোল্টেজ (V) হলো চাপ, "
            "কারেন্ট (A) হলো প্রবাহের হার এবং রোধ (Ω) প্রবাহে বাধা দেয় (ওহমের সূত্র: V = I × R)।"
        ),
        content_banglish=(
            "Electricity holo conductor diye electric charge-er probaho. Voltage (V) holo chap, Current (A) holo rate, ebong Resistance (Ω) badha dey (V = I × R)."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-water-boiling",
        title="Boiling & Freezing Points of Water",
        category="science",
        keywords=("boiling", "freezing", "celsius", "fahrenheit", "100", "temperature", "পানি ফোটে", "বরফ"),
        phrases=("boiling point of water", "freezing point of water", "when does water boil"),
        content_en=(
            "At standard sea-level atmospheric pressure, pure water freezes at 0°C (32°F) and boils at 100°C (212°F). "
            "At higher altitudes, lower air pressure makes water boil at a lower temperature."
        ),
        content_bn=(
            "স্বাভাবিক বায়ুচাপে বিশুদ্ধ পানি ০° সেলসিয়াসে (৩২°F) জমে বরফ হয় এবং ১০০° সেলসিয়াসে (২১২°F) ফোটে।"
        ),
        content_banglish=(
            "Shavabik bayuchape bishuddho pani 0°C (32°F) e jome borof hoy ebong 100°C (212°F) e fote."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-human-body",
        title="Human Heart, Brain & DNA",
        category="science",
        keywords=("heart", "brain", "dna", "blood", "cell", "lungs", "হৃৎপিণ্ড", "মস্তিষ্ক", "ডিএনএ"),
        phrases=("what is dna", "how does the heart work", "what does the brain do"),
        content_en=(
            "The human heart pumps blood carrying oxygen and nutrients throughout the body. The brain coordinates "
            "thought, memory, and movement. DNA (deoxyribonucleic acid) stores the genetic instructions inside "
            "living cells."
        ),
        content_bn=(
            "মানুষের হৃৎপিণ্ড সারা শরীরে অক্সিজেন ও পুষ্টিযুক্ত রক্ত পাম্প করে। মস্তিষ্ক চিন্তা, স্মৃতি ও নড়াচড়া নিয়ন্ত্রণ করে। "
            "DNA জীবকোষের জিনগত তথ্য সংরক্ষণ করে।"
        ),
        content_banglish=(
            "Heart shara shorire rokto pump kore, brain chinta o smriti control kore, ebong DNA kosh-e genetic tothyo rakhe."
        ),
    ),
    # --- Technology & Artificial Intelligence ---
    ReferenceDocument(
        doc_id="ref-ai",
        title="Artificial Intelligence (AI)",
        category="technology",
        keywords=("artificial intelligence", "ai", "কৃত্রিম বুদ্ধিমত্তা", "smart", "automation", "chatbot", "llm"),
        phrases=("what is artificial intelligence", "what is ai", "ai ki", "define artificial intelligence", "কৃত্রিম বুদ্ধিমত্তা কী", "এআই কী"),
        content_en=(
            "Artificial Intelligence (AI) is a branch of computer science focused on building systems that perform "
            "tasks typically requiring human intelligence—such as understanding language, recognizing patterns, "
            "answering questions, and making predictions from data."
        ),
        content_bn=(
            "কৃত্রিম বুদ্ধিমত্তা (AI) হলো কম্পিউটার বিজ্ঞানের এমন একটি শাখা, যা ভাষা বোঝা, প্যাটার্ন শনাক্ত করা, "
            "প্রশ্নের উত্তর দেওয়া এবং ডেটা থেকে পূর্বাভাস দেওয়ার মতো মানবিক বুদ্ধিমত্তাসম্পন্ন কাজ কম্পিউটারের মাধ্যমে সম্পন্ন করে।"
        ),
        content_banglish=(
            "Artificial Intelligence (AI) holo computer science-er emon shakha, ja bhasha bojha, pattern chinte para, "
            "proshner uttor deya ebong data theke prediction korar moto kaj kore."
        ),
        details_en=(
            "Modern AI includes rule-based systems (predictable, fast, offline), machine learning (learns patterns "
            "from data), and large language models (LLMs, strong at open-ended text but requiring significant compute)."
        ),
        details_bn=(
            "আধুনিক AI-এর মধ্যে রয়েছে নিয়ম-ভিত্তিক সিস্টেম (দ্রুত ও অফলাইন), মেশিন লার্নিং (ডেটা থেকে শেখে) "
            "এবং লার্জ ল্যাঙ্গুয়েজ মডেল বা LLM (উন্মুক্ত টেক্সট তৈরিতে শক্তিশালী, তবে বেশি কম্পিউট দরকার)।"
        ),
        details_banglish=(
            "Modern AI-er moddhe ache rule-based system (druto, offline), machine learning (data theke shekhe) "
            "o LLM (boro compute dorkar)."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-machine-learning",
        title="Machine Learning & Neural Networks",
        category="technology",
        keywords=("machine learning", "ml", "deep learning", "neural network", "training", "মেশিন লার্নিং"),
        phrases=("what is machine learning", "what is deep learning", "what is a neural network", "ai vs ml", "difference between ai and machine learning"),
        content_en=(
            "Machine Learning (ML) is a subset of AI where algorithms learn patterns from example data instead of "
            "following only hand-written rules. Deep learning uses multi-layer neural networks inspired by "
            "connections in the brain to excel at vision, speech, and language."
        ),
        content_bn=(
            "মেশিন লার্নিং (ML) হলো AI-এর একটি উপশাখা, যেখানে প্রোগ্রামগুলো শুধু হাতে লেখা নিয়মের ওপর নির্ভর না করে "
            "ডেটা থেকে প্যাটার্ন শিখে সিদ্ধান্ত নেয়। ডিপ লার্নিং বহুস্তরবিশিষ্ট নিউরাল নেটওয়ার্ক ব্যবহার করে।"
        ),
        content_banglish=(
            "Machine Learning (ML) holo AI-er ekti ongsho jekhane algorithm example data theke pattern shekhe. "
            "Deep learning multi-layer neural network use kore."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-offline-vs-online-ai",
        title="Offline AI vs Online AI",
        category="technology",
        keywords=("offline ai", "online ai", "local llm", "ollama", "cloud ai", "অফলাইন এআই", "অনলাইন এআই"),
        phrases=("offline ai vs online ai", "difference between offline and online ai", "how does offline ai work", "how are you working offline"),
        content_en=(
            "Offline AI runs locally without internet using deterministic rules, database queries, and optional "
            "local models—it is fast, private, and free from API costs, though open-ended reasoning depends on "
            "whether a local LLM is installed. Online AI uses cloud LLMs for broad open-ended reasoning but needs "
            "internet, API cost, and strict privacy controls."
        ),
        content_bn=(
            "অফলাইন AI ইন্টারনেট ছাড়াই স্থানীয় নিয়ম, ডেটাবেস কোয়েরি এবং ঐচ্ছিক লোকাল মডেল ব্যবহার করে চলে—এটি দ্রুত "
            "ও গোপনীয়তা-বান্ধব। অনলাইন AI ক্লাউড মডেলের মাধ্যমে বিস্তৃত যুক্তি দিতে পারে, তবে ইন্টারনেট ও গোপনীয়তা নিয়ন্ত্রণ প্রয়োজন।"
        ),
        content_banglish=(
            "Offline AI internet charai local rules, database query o optional local model diye chole—fast o private. "
            "Online AI cloud LLM diye open-ended reasoning dey, kintu internet o privacy control lage."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-internet-api",
        title="Internet & APIs",
        category="technology",
        keywords=("internet", "api", "http", "https", "website", "server", "client", "ইন্টারনেট", "এপিআই"),
        phrases=("what is an api", "what is the internet", "how does the internet work", "http vs https"),
        content_en=(
            "The internet is a global network linking computers via shared protocols (like TCP/IP and HTTP). "
            "An API (Application Programming Interface) is a defined contract allowing one software system "
            "to request data or actions from another. HTTPS encrypts web traffic for security."
        ),
        content_bn=(
            "ইন্টারনেট হলো একটি বৈশ্বিক নেটওয়ার্ক যা কম্পিউটারগুলোকে সংযুক্ত করে। API হলো এমন একটি মাধ্যম যার মাধ্যমে "
            "একটি সফটওয়্যার অন্য একটি সফটওয়্যারের সাথে ডেটা আদান-প্রদান করে। HTTPS ট্রাফিক এনক্রিপ্ট করে নিরাপত্তা দেয়।"
        ),
        content_banglish=(
            "Internet holo global network. API holo emon interface jar madhyome dui software kotha bole. HTTPS traffic encrypt kore."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-computer-basics",
        title="CPU, GPU, RAM & Storage",
        category="technology",
        keywords=("cpu", "gpu", "ram", "ssd", "hdd", "storage", "processor", "memory", "কম্পিউটার", "র‍্যাম"),
        phrases=("difference between ram and storage", "cpu vs gpu", "what is ram", "what is cpu"),
        content_en=(
            "The CPU is a computer's main general-purpose processor. A GPU handles many parallel calculations "
            "(great for graphics and AI). RAM is fast temporary working memory cleared when powered off, while "
            "Storage (SSD/HDD) keeps your files permanently."
        ),
        content_bn=(
            "CPU হলো কম্পিউটারের মূল প্রসেসর। GPU একসাথে অনেক সমান্তরাল গণনা করে (গ্রাফিক্স ও AI-এর জন্য উপযোগী)। "
            "RAM হলো অস্থায়ী দ্রুত মেমোরি, আর SSD/HDD স্থায়ীভাবে ফাইল সংরক্ষণ করে।"
        ),
        content_banglish=(
            "CPU holo mul processor, GPU parallel kaj kore (graphics/AI), RAM temporary memory, r SSD/HDD sthayi storage."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-database-sql",
        title="Databases & SQL",
        category="technology",
        keywords=("database", "sql", "postgresql", "postgres", "sqlite", "ডেটাবেস"),
        phrases=("what is a database", "what is sql", "sql vs nosql"),
        content_en=(
            "A database stores structured data reliably so apps can search, update, and protect records. "
            "Relational databases (like PostgreSQL and SQLite) organize data into tables and use SQL "
            "(Structured Query Language) for queries and transactions."
        ),
        content_bn=(
            "ডেটাবেস সুসংগঠিতভাবে ডেটা সংরক্ষণ করে। রিলেশনাল ডেটাবেস (যেমন PostgreSQL ও SQLite) টেবিলে ডেটা রাখে "
            "এবং SQL ব্যবহার করে নিরাপদে ডেটা খোঁজা ও হালনাগাদ করা যায়।"
        ),
        content_banglish=(
            "Database structured data rakhe. PostgreSQL ba SQLite table-e data rakhe ebong SQL diye query kore."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-cybersecurity",
        title="Cybersecurity & Online Safety",
        category="technology",
        keywords=("cybersecurity", "security", "phishing", "password", "encryption", "otp", "scam", "সাইবার নিরাপত্তা", "ফিশিং"),
        phrases=("what is cybersecurity", "what is phishing", "how to stay safe online", "what is encryption"),
        content_en=(
            "Cybersecurity protects accounts, devices, and data from unauthorized access. Key habits: use unique "
            "strong passwords with 2FA, never share OTPs or PINs, verify website URLs before paying, and keep "
            "software updated. Encryption scrambles data so only authorized keys can read it."
        ),
        content_bn=(
            "সাইবার নিরাপত্তা অ্যাকাউন্ট ও ডেটাকে অননুমোদিত প্রবেশ থেকে রক্ষা করে। শক্তিশালী আলাদা পাসওয়ার্ড ও 2FA "
            "ব্যবহার করুন, OTP/PIN কখনো শেয়ার করবেন না এবং পেমেন্টের আগে ওয়েবসাইটের ঠিকানা যাচাই করুন।"
        ),
        content_banglish=(
            "Strong password o 2FA use korun, OTP/PIN kokhono share korben na, r payment-er age link verify korun."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-blockchain",
        title="Cloud Computing Basics",
        category="technology",
        keywords=("cloud computing", "cloud", "aws", "azure", "gcp", "ক্লাউড"),
        phrases=("what is cloud computing", "how does the cloud work"),
        content_en=(
            "Cloud computing delivers servers, databases, storage, and software over the internet on demand, "
            "so businesses can scale without buying and maintaining physical hardware themselves."
        ),
        content_bn=(
            "ক্লাউড কম্পিউটিং হলো ইন্টারনেটের মাধ্যমে প্রয়োজন অনুযায়ী সার্ভার, স্টোরেজ, ডেটাবেস ও সফটওয়্যার ব্যবহারের ব্যবস্থা।"
        ),
        content_banglish=(
            "Cloud computing holo internet-er madhyome server, storage o software demand onujayi use kora."
        ),
    ),
    # --- Mathematics & Everyday Logic ---
    ReferenceDocument(
        doc_id="ref-math-basics",
        title="Percentages, Averages & Profit/Loss",
        category="mathematics",
        keywords=("percentage", "percent", "average", "profit", "loss", "prime number", "fibonacci", "শতাংশ", "গড়", "লাভ", "ক্ষতি"),
        phrases=("what is a prime number", "how to calculate percentage", "how to calculate discount", "how to calculate average"),
        content_en=(
            "Quick formulas: Percentage = (Part / Whole) × 100. Discounted Price = Original × (1 − Discount%/100). "
            "Average = Sum of values / Count. Profit % = (Selling − Cost) / Cost × 100. "
            "Tip: you can type math like '20% off 1500' or '(450 + 320) * 1.05' directly and I will calculate it offline!"
        ),
        content_bn=(
            "সহজ সূত্র: শতাংশ = (অংশ / মোট) × ১০০। ছাড়ের পর দাম = আসল দাম × (১ − ছাড়%/১০০)। "
            "গড় = যোগফল / সংখ্যা। আপনি সরাসরি '20% off 1500' বা '450 + 320' লিখে হিসাব করতে পারেন।"
        ),
        content_banglish=(
            "Sutro: Percentage = (Part / Whole) × 100. Discount price = Original × (1 − %/100). "
            "Shorashori '20% off 1500' likhle ami offline hisab kore dibo!"
        ),
    ),
    ReferenceDocument(
        doc_id="ref-prime-numbers",
        title="Prime Numbers",
        category="mathematics",
        keywords=("prime", "primes", "মৌলিক সংখ্যা"),
        phrases=("what is a prime number", "first ten prime numbers", "moulik songkha ki"),
        content_en=(
            "A prime number is a whole number greater than 1 that has exactly two positive divisors: 1 and itself. "
            "The first ten prime numbers are 2, 3, 5, 7, 11, 13, 17, 19, 23, and 29. Note that 2 is the only even prime."
        ),
        content_bn=(
            "মৌলিক সংখ্যা হলো ১-এর চেয়ে বড় এমন পূর্ণসংখ্যা যাকে কেবল ১ এবং সেই সংখ্যাটি দিয়েই নিঃশেষে ভাগ করা যায়। "
            "প্রথম ১০টি মৌলিক সংখ্যা: ২, ৩, ৫, ৭, ১১, ১৩, ১৭, ১৯, ২৩ ও ২৯।"
        ),
        content_banglish=(
            "Prime number holo 1-er cheye boro emon songkha ja shudhu 1 o nijer dara bhag jay. "
            "Prothom 10-ti: 2, 3, 5, 7, 11, 13, 17, 19, 23, 29."
        ),
    ),
    # --- History, Culture & Education ---
    ReferenceDocument(
        doc_id="ref-history-1971",
        title="Bangladesh Liberation War (1971)",
        category="history",
        keywords=("1971", "liberation war", "independence", "মুক্তিযুদ্ধ", "স্বাধীনতা", "26 march", "16 december"),
        phrases=("when did bangladesh gain independence", "about 1971", "independence day of bangladesh", "victory day of bangladesh"),
        content_en=(
            "Bangladesh declared independence on 26 March 1971 and achieved victory on 16 December 1971 following "
            "the nine-month Liberation War. 26 March is observed as Independence Day and 16 December as Victory Day."
        ),
        content_bn=(
            "১৯৭১ সালের ২৬ মার্চ বাংলাদেশের স্বাধীনতা ঘোষিত হয় এবং নয় মাসের মুক্তিযুদ্ধের পর ১৬ ডিসেম্বর বিজয় অর্জিত হয়। "
            "২৬ মার্চ স্বাধীনতা দিবস ও ১৬ ডিসেম্বর বিজয় দিবস।"
        ),
        content_banglish=(
            "1971 shaler 26 March shadhinota ghoshona hoy ebong 9 masher muktijuddher por 16 December bijoy orjito hoy."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-language-day",
        title="International Mother Language Day (21 February)",
        category="history",
        keywords=("21 february", "ekushey", "mother language", "language movement", "1952", "একুশে", "ভাষা আন্দোলন"),
        phrases=("what is 21 february", "international mother language day", "ekushey february", "bhasha andolon"),
        content_en=(
            "21 February commemorates the 1952 Bengali Language Movement in Dhaka, honoring those who gave their "
            "lives for recognition of Bangla. UNESCO proclaimed 21 February as International Mother Language Day in 1999."
        ),
        content_bn=(
            "২১ ফেব্রুয়ারি ১৯৫২ সালের ভাষা আন্দোলনের স্মরণে পালিত হয়। ইউনেস্কো ১৯৯৯ সালে দিনটিকে "
            "আন্তর্জাতিক মাতৃভাষা দিবস হিসেবে স্বীকৃতি দেয়।"
        ),
        content_banglish=(
            "21 February 1952 shaler Bangla Bhasha Andolon-ke shoron kore. UNESCO 1999 shale din-tike International Mother Language Day ghoshona kore."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-scientific-method",
        title="The Scientific Method & Study Tips",
        category="education",
        keywords=("scientific method", "hypothesis", "experiment", "study", "learning", "exam", "পড়াশোনা", "বৈজ্ঞানিক পদ্ধতি"),
        phrases=("what is the scientific method", "how to study effectively", "how to learn faster"),
        content_en=(
            "The scientific method follows five core steps: (1) Observe and ask a question, (2) Form a testable "
            "hypothesis, (3) Run a controlled experiment, (4) Analyze the data, and (5) Draw a conclusion and share results."
        ),
        content_bn=(
            "বৈজ্ঞানিক পদ্ধতির ৫টি মূল ধাপ: (১) পর্যবেক্ষণ ও প্রশ্ন করা, (২) অনুমান বা হাইপোথিসিস গঠন, "
            "(৩) পরীক্ষা পরিচালনা, (৪) তথ্য বিশ্লেষণ এবং (৫) সিদ্ধান্তে পৌঁছানো।"
        ),
        content_banglish=(
            "Scientific method-er 5 dhap: (1) Observe o proshno, (2) Hypothesis, (3) Experiment, (4) Data analysis, (5) Conclusion."
        ),
    ),
    # --- Analytical Comparisons & Practical Everyday Advice ---
    ReferenceDocument(
        doc_id="ref-cod-vs-online",
        title="Cash on Delivery vs Online Payment",
        category="commerce_analysis",
        keywords=("cod vs online", "cash on delivery", "online payment", "pros and cons", "advantages", "disadvantages", "ক্যাশ অন বনাম অনলাইন"),
        phrases=("cod vs online payment", "cash on delivery vs online", "advantages of online payment", "pros and cons of cod"),
        content_en=(
            "Cash on Delivery (COD): Pros — pay only when receiving the parcel, convenient for first-time buyers. "
            "Cons — requires exact cash and may limit contactless drop-off. "
            "Online Payment (e.g., SSLCOMMERZ when enabled): Pros — fast checkout, digital receipt, server-verified status. "
            "Cons — requires a digital wallet/card and careful URL checks."
        ),
        content_bn=(
            "ক্যাশ অন ডেলিভারি (COD): সুবিধা—পণ্য হাতে পেয়ে টাকা দেওয়া যায়। অসুবিধা—নগদ টাকা রাখতে হয়। "
            "অনলাইন পেমেন্ট (SSLCOMMERZ): সুবিধা—দ্রুত চেকআউট ও ডিজিটাল রসিদ। অসুবিধা—কার্ড/মোবাইল ব্যাংকিং প্রয়োজন।"
        ),
        content_banglish=(
            "COD subidha: parcel peye taka deya jay; osubidha: cash rakhte hoy. "
            "Online payment subidha: fast checkout o digital receipt; osubidha: wallet/card dorkar."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-online-shopping-guide",
        title="Smart Online Shopping & Product Comparison",
        category="everyday",
        keywords=("choose a phone", "how to buy", "save money", "grocery", "groceries", "shopping tips", "smart shopping", "কেনাকাটা", "সাশ্রয়"),
        phrases=("how to save money on groceries", "how to choose a phone", "how to compare products", "tips for online shopping"),
        content_en=(
            "Practical checklist when comparing products online: (1) Compare price per unit/weight (e.g., per kg), "
            "(2) Check stock availability and seller rating, (3) Read return/warranty policy before ordering, "
            "and (4) Verify total cost including delivery fee and valid coupons."
        ),
        content_bn=(
            "অনলাইনে পণ্য তুলনার চেকলিস্ট: (১) প্রতি কেজি বা ইউনিটের দাম তুলনা করুন, (২) স্টক ও সেলার রেটিং দেখুন, "
            "(৩) অর্ডারের আগে রিটার্ন নীতিমালা পড়ুন এবং (৪) ডেলিভারি ফি ও কুপনসহ মোট খরচ মিলিয়ে নিন।"
        ),
        content_banglish=(
            "Online product compare checklist: (1) Per kg/unit dam milan, (2) Stock o seller rating dekhun, "
            "(3) Return policy porun, (4) Delivery fee o coupon shoho total dam check korun."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-solar-energy",
        title="Advantages & Disadvantages of Solar Energy",
        category="analytical",
        keywords=("solar", "solar energy", "renewable", "battery", "সৌরশক্তি", "সোলার"),
        phrases=("advantages of solar energy", "pros and cons of solar", "solar energy benefits"),
        content_en=(
            "Solar energy advantages: renewable, low operating cost, quiet, and cuts electricity bills. "
            "Disadvantages: higher upfront panel/battery cost, lower output on cloudy days or at night, "
            "and space needed for panels."
        ),
        content_bn=(
            "সৌরশক্তির সুবিধা: নবায়নযোগ্য, চলমান খরচ কম এবং বিদ্যুৎ বিল কমায়। "
            "অসুবিধা: শুরুতে প্যানেল ও ব্যাটারির খরচ বেশি এবং রাতে বা মেঘলা দিনে উৎপাদন কমে যায়।"
        ),
        content_banglish=(
            "Solar energy subidha: renewable, kom operating cost, bill komay. "
            "Osubidha: shurute cost beshi ebong rate/meghla dine output kom."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-bangladesh-rice",
        title="Common Rice Varieties in Bangladesh",
        category="everyday",
        keywords=("chinigura", "miniket", "najirshail", "nazirshail", "basmati", "polao", "rice variety", "চিনিগুঁড়া", "মিনিকেট", "নাজিরশাইল"),
        phrases=("types of rice", "chinigura vs basmati", "best rice for polao", "difference between miniket and najirshail"),
        content_en=(
            "Popular Bangladeshi rice varieties: Chinigura is a short, aromatic grain prized for polao and biryani; "
            "Miniket is a slender, everyday white rice; Najirshail is thin and fluffy, great for daily meals; "
            "Basmati is long-grain aromatic rice often used for special dishes."
        ),
        content_bn=(
            "বাংলাদেশের জনপ্রিয় চাল: চিনিগুঁড়া (পোলাও ও বিরিয়ানির জন্য সুগন্ধি ছোট চাল), মিনিকেট (দৈনন্দিন চিকন চাল), "
            "নাজিরশাইল (ঝরঝরে দৈনন্দিন চাল) এবং বাসমতি (লম্বা সুগন্ধি চাল)।"
        ),
        content_banglish=(
            "Bangladesher jonopriyo chal: Chinigura (polao/biryani sugondhi chal), Miniket (daily chikon chal), "
            "Najirshail (jhorjhore chal) o Basmati (lomba sugondhi chal)."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-healthy-basics",
        title="Balanced Diet & Everyday Health Basics",
        category="everyday",
        keywords=("healthy", "diet", "protein", "nutrition", "water drink", "sleep", "স্বাস্থ্য", "পুষ্টি"),
        phrases=("what is a balanced diet", "how much water", "healthy eating tips"),
        content_en=(
            "A balanced diet includes complex carbohydrates (rice, oats), lean protein (fish, lentils, eggs), "
            "vegetables and fruits for vitamins/fiber, healthy fats, and adequate clean water each day. "
            "For personal medical questions, always consult a qualified doctor."
        ),
        content_bn=(
            "সুষম খাদ্যে শর্করা (ভাত/রুটি), আমিষ (মাছ, ডাল, ডিম), শাকসবজি, ফলমূল, পরিমিত ভালো চর্বি ও পর্যাপ্ত বিশুদ্ধ পানি "
            "থাকা দরকার। ব্যক্তিগত চিকিৎসা পরামর্শের জন্য সবসময় চিকিৎসকের সাথে কথা বলুন।"
        ),
        content_banglish=(
            "Balanced diet-e shorkora, protein (mach/dal/dim), shaksobji, fol o porjapto pani thaka dorkar. "
            "Medical proshner jonno doctor-er poramorsho nin."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-remote-work",
        title="Remote Work Pros & Cons",
        category="analytical",
        keywords=("remote work", "work from home", "wfh", "freelance", "বাসা থেকে কাজ"),
        phrases=("pros and cons of remote work", "advantages of remote work", "remote work vs office"),
        content_en=(
            "Remote work pros: no commute, flexible schedule, and location freedom. "
            "Cons: harder team collaboration, potential distractions at home, and blurred work-life boundaries."
        ),
        content_bn=(
            "রিমোট কাজের সুবিধা: যাতায়াত সময় বাঁচে ও নমনীয় সময়সূচি। অসুবিধা: দলগত সমন্বয়ে বাড়তি চেষ্টা লাগে "
            "এবং কাজ ও ব্যক্তিগত জীবনের সীমা বজায় রাখা কঠিন হতে পারে।"
        ),
        content_banglish=(
            "Remote work subidha: commute nei, flexible time. Osubidha: team coordination kothin o work-life boundary mix hoye jete pare."
        ),
    ),
    ReferenceDocument(
        doc_id="ref-ecommerce-how",
        title="How Online Marketplaces Work",
        category="commerce_analysis",
        keywords=("marketplace", "ecommerce", "e-commerce", "multi-vendor", "how ecommerce works", "ই-কমার্স"),
        phrases=("how does ecommerce work", "what is a multi-vendor marketplace", "what is nexhaat"),
        content_en=(
            "A multi-vendor marketplace like NexHaat connects multiple approved sellers with customers on one "
            "platform. Product listings, inventory, cart totals, payments, order status, and delivery tracking "
            "are managed by the server so prices and orders remain reliable."
        ),
        content_bn=(
            "নেক্সহাটের মতো মাল্টি-ভেন্ডর মার্কেটপ্লেস অনুমোদিত অনেক সেলারকে এক প্ল্যাটফর্মে ক্রেতাদের সাথে যুক্ত করে। "
            "দাম, স্টক, কার্ট, পেমেন্ট ও অর্ডার ট্র্যাকিং সার্ভার থেকে নিয়ন্ত্রিত হয়।"
        ),
        content_banglish=(
            "NexHaat-er moto multi-vendor marketplace approved seller-der shathe customer-der jukto kore. "
            "Dam, stock, cart, payment o order server-side verified."
        ),
    ),
)
