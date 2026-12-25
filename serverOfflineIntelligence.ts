/**
 * Pure TypeScript intelligence helpers for NexHaat Express Offline AI:
 * - Curated bilingual (EN/BN/Banglish) local reference knowledge corpus (source_type: 'local_reference')
 * - Per-user/session isolated structured conversation memory (ConversationContextEngine mirror)
 * - Follow-up reference detection, structured entity extraction, multi-intent analysis
 * - Answer quality & diversity validator preventing repetitive generic fallbacks
 *
 * Strictly zero external dependencies and zero network/LLM calls.
 */

export interface ReferenceDoc {
  doc_id: string;
  title: string;
  category: string;
  keywords: string[];
  phrases: string[];
  content_en: string;
  content_bn: string;
  content_banglish: string;
  details_en?: string;
  details_bn?: string;
  details_banglish?: string;
  source: string;
  source_type: 'local_reference' | 'verified_policy';
}

export interface ContextTurn {
  role: 'user' | 'assistant';
  content: string;
  language: string;
  intent: string;
  answer_source: string;
  ts: number;
}

export interface SessionMemoryState {
  turns: ContextTurn[];
  active_topic: string | null;
  last_intent: string | null;
  last_query_term: string | null;
  last_products: Array<Record<string, unknown>>;
  last_shops: Array<Record<string, unknown>>;
  last_constraints: {
    max_price?: number | null;
    sort_by?: string | null;
    locations?: string[];
  };
  last_knowledge_doc_id: string | null;
  last_answer_sig: string | null;
  recent_fallback_sigs: string[];
  pending_clarification: string | null;
  updated_at: number;
}

export interface StructuredEntities {
  max_price: number | null;
  order_number: string | null;
  products: string[];
  locations: string[];
  brands: string[];
  quantities: Array<{ amount: string; unit: string }>;
  delivery_preferences: string[];
  timeframes: string[];
}

export interface QualityValidation {
  passed: boolean;
  relevance_ok: boolean;
  language_matched: boolean;
  context_ok: boolean;
  no_unsupported_claims: boolean;
  repeated_fallback: boolean;
  answer_signature: string;
  issues: string[];
}

export const OFFLINE_REFERENCE_DOCS: ReferenceDoc[] = [
  {
    doc_id: 'ref-bangladesh',
    title: 'Bangladesh',
    category: 'geography',
    keywords: ['bangladesh', 'বাংলাদেশ', 'country', 'dhaka', 'capital', 'taka', 'bengali', 'bangla', 'পদ্মা'],
    phrases: ['what is bangladesh', 'about bangladesh', 'tell me about bangladesh', 'bangladesh ki', 'বাংলাদেশ কী', 'বাংলাদেশ সম্পর্কে'],
    content_en:
      'Bangladesh is a sovereign country in South Asia on the fertile delta of the Padma (Ganges), Jamuna (Brahmaputra), and Meghna rivers. Its capital is Dhaka, its official language is Bengali (Bangla), and its currency is the Bangladeshi Taka (BDT / ৳).',
    content_bn:
      'বাংলাদেশ দক্ষিণ এশিয়ার একটি স্বাধীন রাষ্ট্র, যা পদ্মা, যমুনা ও মেঘনা নদীর উর্বর ব-দ্বীপে অবস্থিত। এর রাজধানী ঢাকা, রাষ্ট্রভাষা বাংলা এবং মুদ্রা বাংলাদেশি টাকা (BDT / ৳)।',
    content_banglish:
      'Bangladesh South Asia-r ekti shadhin desh, ja Padma, Jamuna o Meghna nodir b-dwip e obosthito. Er rajdhani Dhaka, vasha Bangla ebong mudra Taka (BDT / ৳).',
    details_en:
      'Key facts: independence was achieved in 1971. Major cities include Dhaka, Chattogram, Khulna, Rajshahi, Sylhet, Barishal, Rangpur, and Mymensingh. Notable landmarks include the Sundarbans and Cox’s Bazar.',
    details_bn:
      'গুরুত্বপূর্ণ তথ্য: ১৯৭১ সালে স্বাধীনতা অর্জন। প্রধান শহর: ঢাকা, চট্টগ্রাম, খুলনা, রাজশাহী, সিলেট, বরিশাল, রংপুর ও ময়মনসিংহ। সুন্দরবন ও কক্সবাজার বিশ্বখ্যাত।',
    details_banglish:
      '1971 shale shadhinota orjon. Prodhan shohor: Dhaka, Chattogram, Khulna, Rajshahi, Sylhet, Barishal, Rangpur, Mymensingh.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-dhaka',
    title: 'Dhaka',
    category: 'geography',
    keywords: ['dhaka', 'ঢাকা', 'capital of bangladesh', 'buriganga', 'বুড়িগঙ্গা'],
    phrases: ['capital of bangladesh', 'what is dhaka', 'about dhaka', 'bangladesher rajdhani', 'বাংলাদেশের রাজধানী'],
    content_en:
      'Dhaka is the capital and largest city of Bangladesh, located along the Buriganga River in central Bangladesh. It is the country’s main economic, educational, cultural, and e-commerce hub.',
    content_bn:
      'ঢাকা বাংলাদেশের রাজধানী ও বৃহত্তম শহর, যা বুড়িগঙ্গা নদীর তীরে অবস্থিত। এটি দেশের প্রধান অর্থনৈতিক, শিক্ষা ও বাণিজ্যিক কেন্দ্র।',
    content_banglish:
      'Dhaka Bangladesher rajdhani o sobcheye boro shohor, Buriganga nodir tire obosthito.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-sundarbans',
    title: 'Sundarbans',
    category: 'geography',
    keywords: ['sundarbans', 'sundarban', 'সুন্দরবন', 'mangrove', 'royal bengal tiger'],
    phrases: ['what is the sundarbans', 'about sundarbans', 'sundarban ki', 'সুন্দরবন কী'],
    content_en:
      'The Sundarbans is the world’s largest mangrove forest, spanning southwestern Bangladesh and eastern India. It is a UNESCO World Heritage Site and home to the Royal Bengal Tiger.',
    content_bn:
      'সুন্দরবন বিশ্বের বৃহত্তম ম্যানগ্রোভ বন, যা ইউনেস্কোর বিশ্ব ঐতিহ্যবাহী স্থান এবং রয়েল বেঙ্গল টাইগারের আবাসস্থল।',
    content_banglish:
      'Sundarbans bishwer brihottom mangrove bon, UNESCO World Heritage Site ebong Royal Bengal Tiger-er bashbhumi.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-asia-capitals',
    title: 'Major Countries & Capitals',
    category: 'geography',
    keywords: ['japan', 'tokyo', 'india', 'delhi', 'nepal', 'kathmandu', 'pakistan', 'islamabad', 'china', 'beijing', 'uk', 'london', 'usa', 'washington', 'france', 'paris', 'capital', 'রাজধানী'],
    phrases: ['capital of japan', 'capital of india', 'capital of nepal', 'capital of france', 'capital of uk', 'capital of usa', 'capital of china', 'capital of pakistan'],
    content_en:
      'Common capitals: Bangladesh → Dhaka, India → New Delhi, Nepal → Kathmandu, Pakistan → Islamabad, China → Beijing, Japan → Tokyo, UK → London, France → Paris, USA → Washington, D.C.',
    content_bn:
      'প্রধান রাজধানী: বাংলাদেশ → ঢাকা, ভারত → নয়াদিল্লি, নেপাল → কাঠমান্ডু, পাকিস্তান → ইসলামাবাদ, চীন → বেইজিং, জাপান → টোকিও, যুক্তরাজ্য → লন্ডন, ফ্রান্স → প্যারিস, যুক্তরাষ্ট্র → ওয়াশিংটন ডি.সি.।',
    content_banglish:
      'Rajdhani: Bangladesh → Dhaka, India → New Delhi, Nepal → Kathmandu, China → Beijing, Japan → Tokyo, UK → London, France → Paris, USA → Washington, D.C.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-earth-continents-oceans',
    title: 'Earth, Continents & Oceans',
    category: 'geography',
    keywords: ['earth', 'continent', 'continents', 'ocean', 'oceans', 'pacific', 'atlantic', 'indian ocean', 'পৃথিবী', 'মহাদেশ', 'মহাসাগর'],
    phrases: ['how many continents', 'how many oceans', 'largest ocean', 'about earth'],
    content_en:
      'Earth has 7 continents (Asia, Africa, North America, South America, Antarctica, Europe, Australia) and 5 major oceans (Pacific, Atlantic, Indian, Southern, Arctic). The Pacific Ocean is the largest, and Asia is the largest continent.',
    content_bn:
      'পৃথিবীতে ৭টি মহাদেশ ও ৫টি প্রধান মহাসাগর রয়েছে। সবচেয়ে বড় মহাসাগর প্রশান্ত এবং সবচেয়ে বড় মহাদেশ এশিয়া।',
    content_banglish:
      'Prithibite 7-ti mohadesh o 5-ti mohasagor royeche. Sobcheye boro mohasagor Pacific o mohadesh Asia.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-bangladesh-rivers',
    title: 'Major Rivers of Bangladesh',
    category: 'geography',
    keywords: ['river', 'rivers', 'padma', 'jamuna', 'meghna', 'brahmaputra', 'ganges', 'নদী', 'পদ্মা', 'যমুনা', 'মেঘনা'],
    phrases: ['rivers of bangladesh', 'major rivers', 'bangladesher nodi'],
    content_en:
      'Bangladesh’s three major river systems are the Padma (Ganges), Jamuna (Brahmaputra), and Meghna, converging to form one of the world’s largest fertile deltas flowing into the Bay of Bengal.',
    content_bn:
      'বাংলাদেশের প্রধান তিনটি নদী হলো পদ্মা, যমুনা ও মেঘনা, যা বঙ্গোপসাগরে মিলিত হয়ে উর্বর ব-দ্বীপ সৃষ্টি করেছে।',
    content_banglish:
      'Bangladesher prodhan tinti nodi Padma, Jamuna o Meghna.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-sky-blue',
    title: 'Why Is the Sky Blue?',
    category: 'science',
    keywords: ['sky', 'blue', 'rayleigh', 'scattering', 'atmosphere', 'sunlight', 'আকাশ', 'নীল'],
    phrases: ['why is the sky blue', 'why sky is blue', 'akash nil keno', 'আকাশ নীল কেন'],
    content_en:
      'The sky looks blue because of Rayleigh scattering. When sunlight enters Earth’s atmosphere, gas molecules scatter shorter blue wavelengths much more strongly in every direction than longer red wavelengths.',
    content_bn:
      'রেইলি বিচ্ছুরণ (Rayleigh scattering)-এর কারণে আকাশ নীল দেখায়। পৃথিবীর বায়ুমণ্ডলের গ্যাসীয় অণুগুলো লাল রঙের চেয়ে কম তরঙ্গদৈর্ঘ্যের নীল আলোকে সব দিকে অনেক বেশি ছড়িয়ে দেয়।',
    content_banglish:
      'Rayleigh scattering-er karone akash nil dekhay. Bayumondoler onu-gulo lal alor cheye choto torongodoirgher nil aloke shob dike beshi choriye dey.',
    details_en:
      'At sunrise and sunset, sunlight passes through more atmosphere, scattering most blue light away before it reaches your eyes and leaving red and orange hues.',
    details_bn:
      'সূর্যোদয় ও সূর্যাস্তের সময় আলো বেশি পথ অতিক্রম করায় নীল আলো আগেই ছড়িয়ে পড়ে এবং আকাশ লাল/কমলা দেখায়।',
    details_banglish:
      'Surjodoy o surjaster somoy alo beshi poth jay, tai nil alo agei choriye giye akash lal ba komola dekhay.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-photosynthesis',
    title: 'Photosynthesis',
    category: 'science',
    keywords: ['photosynthesis', 'plant', 'plants', 'chlorophyll', 'oxygen', 'সালোকসংশ্লেষণ', 'গাছ'],
    phrases: ['what is photosynthesis', 'how do plants make food', 'saloksongshleshon ki'],
    content_en:
      'Photosynthesis is the process by which green plants convert sunlight, water (H2O), and carbon dioxide (CO2) into glucose and release oxygen (O2) using chlorophyll.',
    content_bn:
      'সালোকসংশ্লেষণ হলো এমন প্রক্রিয়া যার মাধ্যমে সবুজ উদ্ভিদ সূর্যের আলো, পানি ও CO2 ব্যবহার করে খাদ্য তৈরি করে এবং অক্সিজেন ত্যাগ করে।',
    content_banglish:
      'Photosynthesis holo emon prokriya jar madhyome sobuj gach surjer alo, pani o CO2 diye khabar toiri kore ebong oxygen chare.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-gravity',
    title: 'Gravity',
    category: 'science',
    keywords: ['gravity', 'gravitation', 'newton', 'মহাকর্ষ', 'অভিকর্ষ'],
    phrases: ['what is gravity', 'why do things fall', 'gravity ki'],
    content_en:
      'Gravity is the attractive force between objects with mass. On Earth it accelerates falling objects at roughly 9.8 m/s² and keeps our atmosphere and the Moon in place.',
    content_bn:
      'মহাকর্ষ হলো ভরযুক্ত বস্তুগুলোর মধ্যকার আকর্ষণ বল। পৃথিবীতে এর ত্বরণ প্রায় 9.8 m/s²।',
    content_banglish:
      'Gravity holo bhorjukto bostur moddher akorshon bol (prithibite ~9.8 m/s²).',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-water-cycle',
    title: 'Water Cycle & Rain',
    category: 'science',
    keywords: ['water cycle', 'rain', 'evaporation', 'condensation', 'cloud', 'clouds', 'বৃষ্টি', 'মেঘ', 'পানি চক্র'],
    phrases: ['how does rain form', 'what is the water cycle', 'why does it rain', 'বৃষ্টি কীভাবে হয়'],
    content_en:
      'Rain forms through the water cycle: water evaporates under sunlight, cools and condenses into clouds, and falls back as precipitation when droplets grow heavy.',
    content_bn:
      'পানি চক্রের মাধ্যমে বৃষ্টি হয়: পানি বাষ্প হয়ে উপরে ওঠে, ঠান্ডা হয়ে মেঘ তৈরি করে এবং ভারী হয়ে বৃষ্টি হিসেবে ঝরে পড়ে।',
    content_banglish:
      'Water cycle: pani bashpo hoye megh toiri kore, tarpor bhari hoye brishti hoye pore.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-climate-change',
    title: 'Climate Change & Global Warming',
    category: 'science',
    keywords: ['climate change', 'global warming', 'greenhouse', 'co2', 'carbon', 'জলবায়ু পরিবর্তন'],
    phrases: ['what is climate change', 'what is global warming'],
    content_en:
      'Climate change refers to long-term shifts in Earth’s temperature and weather patterns, driven primarily today by greenhouse gas emissions (such as CO2 and methane) from burning fossil fuels.',
    content_bn:
      'জলবায়ু পরিবর্তন হলো পৃথিবীর তাপমাত্রা ও আবহাওয়ার দীর্ঘমেয়াদী পরিবর্তন, যা প্রধানত গ্রিনহাউস গ্যাসের (CO2) কারণে ঘটে।',
    content_banglish:
      'Climate change holo CO2/greenhouse gas-er karone prithibir tapmatra o abohawar dirghomeyadi poriborton.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-solar-system',
    title: 'Solar System & Seasons',
    category: 'science',
    keywords: ['solar system', 'planet', 'planets', 'season', 'seasons', 'সৌরজগৎ', 'গ্রহ', 'ঋতু'],
    phrases: ['what is the solar system', 'how many planets', 'why do we have seasons'],
    content_en:
      'The Solar System has the Sun and 8 planets: Mercury, Venus, Earth, Mars, Jupiter, Saturn, Uranus, and Neptune. Seasons happen because Earth’s axis is tilted about 23.5°.',
    content_bn:
      'সৌরজগতে সূর্য ও ৮টি গ্রহ রয়েছে। পৃথিবীর অক্ষ প্রায় ২৩.৫° হেলে থাকায় ঋতু পরিবর্তন হয়।',
    content_banglish:
      'Solar system-e Surjo o 8-ti groho. Prithibir okkho 23.5° hele thakay ritu poriborton hoy.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-rainbow',
    title: 'Rainbows',
    category: 'science',
    keywords: ['rainbow', 'rainbows', 'refraction', 'রংধনু'],
    phrases: ['how are rainbows formed', 'what causes a rainbow'],
    content_en:
      'A rainbow forms when sunlight refracts and reflects inside raindrops, dispersing into red, orange, yellow, green, blue, indigo, and violet.',
    content_bn:
      'সূর্যের আলো বৃষ্টির ফোঁটায় প্রতিসরিত ও প্রতিফলিত হয়ে সাতটি রঙে বিভক্ত হলে রংধনু তৈরি হয়।',
    content_banglish:
      'Surjer alo brishtir fotay bend o reflect hoye 7-ti ronge bhag hole rongdhonu hoy.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-ai',
    title: 'Artificial Intelligence (AI)',
    category: 'technology',
    keywords: ['artificial intelligence', 'ai', 'কৃত্রিম বুদ্ধিমত্তা', 'automation', 'llm', 'chatbot'],
    phrases: ['what is artificial intelligence', 'what is ai', 'ai ki', 'কৃত্রিম বুদ্ধিমত্তা কী', 'এআই কী'],
    content_en:
      'Artificial Intelligence (AI) is a branch of computer science focused on building systems that perform tasks typically requiring human intelligence—such as understanding language, recognizing patterns, answering questions, and making predictions from data.',
    content_bn:
      'কৃত্রিম বুদ্ধিমত্তা (AI) হলো কম্পিউটার বিজ্ঞানের এমন একটি শাখা, যা ভাষা বোঝা, প্যাটার্ন শনাক্ত করা, প্রশ্নের উত্তর দেওয়া এবং ডেটা থেকে পূর্বাভাস দেওয়ার মতো মানবিক বুদ্ধিমত্তাসম্পন্ন কাজ সম্পন্ন করে।',
    content_banglish:
      'Artificial Intelligence (AI) holo computer science-er emon shakha ja bhasha bojha, pattern chinte para, proshner uttor deya ebong data theke prediction korar moto kaj kore.',
    details_en:
      'Key types: rule-based deterministic systems (fast, predictable, offline), machine learning (learns patterns from examples), and large language models (LLMs, broad open-ended language reasoning requiring heavy compute).',
    details_bn:
      'ধরন: নিয়ম-ভিত্তিক সিস্টেম (দ্রুত ও অফলাইন), মেশিন লার্নিং (ডেটা থেকে শেখে) এবং LLM (উন্মুক্ত টেক্সট তৈরিতে শক্তিশালী)।',
    details_banglish:
      'Types: rule-based system (druto, offline), machine learning (data theke shekhe) o LLM.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-machine-learning',
    title: 'Machine Learning & Neural Networks',
    category: 'technology',
    keywords: ['machine learning', 'ml', 'deep learning', 'neural network', 'মেশিন লার্নিং'],
    phrases: ['what is machine learning', 'what is deep learning', 'ai vs ml', 'difference between ai and machine learning'],
    content_en:
      'Machine Learning (ML) is a subset of AI where systems learn patterns from data instead of relying solely on hand-coded rules. Deep learning uses multi-layer neural networks for vision, speech, and language.',
    content_bn:
      'মেশিন লার্নিং (ML) হলো AI-এর উপশাখা যেখানে প্রোগ্রাম ডেটা থেকে প্যাটার্ন শিখে সিদ্ধান্ত নেয়।',
    content_banglish:
      'Machine Learning (ML) holo AI-er ongsho jekhane algorithm data theke pattern shekhe.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-offline-vs-online-ai',
    title: 'Offline AI vs Online AI',
    category: 'technology',
    keywords: ['offline ai', 'online ai', 'local llm', 'ollama', 'cloud ai', 'অফলাইন এআই'],
    phrases: ['offline ai vs online ai', 'difference between offline and online ai', 'how does offline ai work'],
    content_en:
      'Offline AI runs locally without internet using deterministic rules, database queries, and optional local LLMs—fast, private, and free of API fees. Online AI uses cloud LLMs for broad open-ended reasoning but requires internet, API cost, and privacy controls.',
    content_bn:
      'অফলাইন AI ইন্টারনেট ছাড়াই স্থানীয় নিয়ম ও ডেটাবেস কোয়েরিতে চলে—দ্রুত ও গোপনীয়। অনলাইন AI ক্লাউড মডেলে বিস্তৃত যুক্তি দেয়, তবে ইন্টারনেট ও গোপনীয়তা নিয়ন্ত্রণ দরকার।',
    content_banglish:
      'Offline AI internet charai local rules o database diye chole (fast & private). Online AI cloud LLM diye open-ended reasoning dey.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-internet-api',
    title: 'Internet & APIs',
    category: 'technology',
    keywords: ['internet', 'api', 'http', 'https', 'ইন্টারনেট', 'এপিআই'],
    phrases: ['what is an api', 'what is the internet', 'http vs https'],
    content_en:
      'The internet links computers worldwide over standard protocols like TCP/IP and HTTP. An API is a defined contract letting two software systems exchange data safely. HTTPS encrypts web traffic.',
    content_bn:
      'ইন্টারনেট বিশ্বব্যাপী কম্পিউটারগুলোর সংযোগ নেটওয়ার্ক। API হলো দুই সফটওয়্যারের ডেটা আদান-প্রদানের মাধ্যম। HTTPS ট্রাফিক এনক্রিপ্ট করে।',
    content_banglish:
      'Internet global network. API dui software-er moddhe data adan-prodan kore. HTTPS encrypt kore.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-computer-basics',
    title: 'CPU, GPU, RAM & Storage',
    category: 'technology',
    keywords: ['cpu', 'gpu', 'ram', 'ssd', 'hdd', 'storage', 'র‍্যাম'],
    phrases: ['difference between ram and storage', 'cpu vs gpu', 'what is ram', 'what is cpu'],
    content_en:
      'The CPU is the main general processor. GPUs excel at parallel tasks (graphics & AI). RAM is fast temporary memory cleared on reboot; SSD/HDD stores files permanently.',
    content_bn:
      'CPU মূল প্রসেসর, GPU সমান্তরাল গণনায় শক্তিশালী, RAM অস্থায়ী মেমোরি আর SSD/HDD স্থায়ী স্টোরেজ।',
    content_banglish:
      'CPU main processor, GPU parallel task, RAM temporary memory, SSD/HDD permanent storage.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-database-sql',
    title: 'Databases & SQL',
    category: 'technology',
    keywords: ['database', 'sql', 'postgresql', 'postgres', 'sqlite', 'ডেটাবেস'],
    phrases: ['what is a database', 'what is sql', 'sql vs nosql'],
    content_en:
      'A database stores structured data reliably. Relational databases like PostgreSQL and SQLite use tables and SQL (Structured Query Language) for safe transactions and queries.',
    content_bn:
      'ডেটাবেস সুসংগঠিতভাবে ডেটা রাখে। PostgreSQL ও SQLite টেবিলে ডেটা রেখে SQL দিয়ে নিরাপদ কোয়েরি চালায়।',
    content_banglish:
      'Database structured data rakhe. PostgreSQL o SQLite SQL diye safe query chalay.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-cybersecurity',
    title: 'Cybersecurity & Online Safety',
    category: 'technology',
    keywords: ['cybersecurity', 'phishing', 'password', 'encryption', 'otp', 'scam', 'সাইবার নিরাপত্তা'],
    phrases: ['what is cybersecurity', 'what is phishing', 'how to stay safe online', 'what is encryption'],
    content_en:
      'Protect accounts with unique strong passwords + 2FA, never share OTPs or PINs, verify URLs before paying, and keep devices updated. Encryption scrambles data so only authorized keys can read it.',
    content_bn:
      'শক্তিশালী আলাদা পাসওয়ার্ড ও 2FA ব্যবহার করুন, OTP/PIN কখনো শেয়ার করবেন না এবং পেমেন্টের আগে ঠিকানা যাচাই করুন।',
    content_banglish:
      'Strong password + 2FA use korun, OTP/PIN share korben na, r payment-er age URL check korun.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-history-1971',
    title: 'Bangladesh Liberation War (1971)',
    category: 'history',
    keywords: ['1971', 'liberation war', 'independence', 'মুক্তিযুদ্ধ', 'স্বাধীনতা'],
    phrases: ['when did bangladesh gain independence', 'independence day of bangladesh', 'victory day of bangladesh'],
    content_en:
      'Bangladesh declared independence on 26 March 1971 and achieved victory on 16 December 1971 after the nine-month Liberation War.',
    content_bn:
      '১৯৭১ সালের ২৬ মার্চ স্বাধীনতা ঘোষিত হয় এবং ৯ মাসের মুক্তিযুদ্ধের পর ১৬ ডিসেম্বর বিজয় অর্জিত হয়।',
    content_banglish:
      '1971 shaler 26 March shadhinota ghoshona o 16 December bijoy orjito hoy.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-language-day',
    title: 'International Mother Language Day (21 February)',
    category: 'history',
    keywords: ['21 february', 'ekushey', 'mother language', 'language movement', '1952', 'একুশে', 'ভাষা আন্দোলন'],
    phrases: ['what is 21 february', 'international mother language day', 'ekushey february'],
    content_en:
      '21 February honors the 1952 Bengali Language Movement in Dhaka and was proclaimed International Mother Language Day by UNESCO in 1999.',
    content_bn:
      '২১ ফেব্রুয়ারি ১৯৫২ সালের ভাষা আন্দোলনের স্মরণে পালিত হয়; ১৯৯৯ সালে ইউনেস্কো একে আন্তর্জাতিক মাতৃভাষা দিবস ঘোষণা করে।',
    content_banglish:
      '21 February 1952 shaler Bhasha Andolon smoron kore; UNESCO 1999 shale International Mother Language Day ghoshona kore.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-water-boiling',
    title: 'Boiling & Freezing Points of Water',
    category: 'science',
    keywords: ['boiling', 'freezing', 'celsius', 'fahrenheit', 'পানি ফোটে', 'বরফ'],
    phrases: ['boiling point of water', 'freezing point of water', 'when does water boil'],
    content_en:
      'At sea level, pure water freezes at 0°C (32°F) and boils at 100°C (212°F).',
    content_bn:
      'স্বাভাবিক বায়ুচাপে বিশুদ্ধ পানি ০°C (৩২°F) তাপমাত্রায় জমে ও ১০০°C (২১২°F) তাপমাত্রায় ফোটে।',
    content_banglish:
      'Shavabik bayuchape pani 0°C e jome ebong 100°C e fote.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-prime-numbers',
    title: 'Prime Numbers',
    category: 'mathematics',
    keywords: ['prime', 'primes', 'মৌলিক সংখ্যা'],
    phrases: ['what is a prime number', 'first ten prime numbers', 'moulik songkha ki'],
    content_en:
      'A prime number is an integer greater than 1 divisible only by 1 and itself. The first ten primes are 2, 3, 5, 7, 11, 13, 17, 19, 23, and 29.',
    content_bn:
      'মৌলিক সংখ্যা ১-এর চেয়ে বড় এমন সংখ্যা যা শুধু ১ ও নিজেকে দিয়েই ভাগ যায়। প্রথম ১০টি: ২, ৩, ৫, ৭, ১১, ১৩, ১৭, ১৯, ২৩, ২৯।',
    content_banglish:
      'Prime number 1-er cheye boro ebong shudhu 1 o nijer dara bhag jay (2, 3, 5, 7, 11, 13, 17, 19, 23, 29).',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-cod-vs-online',
    title: 'Cash on Delivery vs Online Payment',
    category: 'commerce_analysis',
    keywords: ['cod vs online', 'pros and cons', 'cash on delivery', 'online payment'],
    phrases: ['cod vs online payment', 'cash on delivery vs online', 'pros and cons of cod'],
    content_en:
      'COD pros: pay on parcel arrival; cons: cash required. Online payment pros: fast checkout & digital receipt; cons: requires digital wallet/card and URL checks.',
    content_bn:
      'COD সুবিধা: হাতে পেয়ে টাকা; অসুবিধা: নগদ রাখতে হয়। অনলাইন পেমেন্ট সুবিধা: দ্রুত চেকআউট ও রসিদ; অসুবিধা: কার্ড/ওয়ালেট দরকার।',
    content_banglish:
      'COD: hate peye taka (cash lagbe). Online: fast checkout o digital receipt (wallet/card lagbe).',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-bangladesh-rice',
    title: 'Common Rice Varieties in Bangladesh',
    category: 'everyday',
    keywords: ['chinigura', 'miniket', 'najirshail', 'basmati', 'rice variety', 'চিনিগুঁড়া', 'মিনিকেট'],
    phrases: ['types of rice', 'chinigura vs basmati', 'best rice for polao'],
    content_en:
      'Chinigura is short aromatic rice for polao/biryani; Miniket is slender everyday rice; Najirshail is thin and fluffy for daily meals; Basmati is long-grain aromatic rice.',
    content_bn:
      'চিনিগুঁড়া (পোলাও/বিরিয়ানির সুগন্ধি চাল), মিনিকেট (দৈনন্দিন চিকন চাল), নাজিরশাইল (ঝরঝরে চাল) এবং বাসমতি (লম্বা সুগন্ধি চাল)।',
    content_banglish:
      'Chinigura (polao/biryani), Miniket (daily chikon), Najirshail (jhorjhore), Basmati (lomba sugondhi).',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-solar-energy',
    title: 'Advantages & Disadvantages of Solar Energy',
    category: 'analytical',
    keywords: ['solar', 'solar energy', 'renewable', 'সৌরশক্তি', 'সোলার'],
    phrases: ['advantages of solar energy', 'pros and cons of solar'],
    content_en:
      'Solar pros: renewable, low running cost, cuts electricity bills. Cons: higher upfront panel/battery cost and lower output at night or on cloudy days.',
    content_bn:
      'সৌরশক্তির সুবিধা: নবায়নযোগ্য ও চলমান খরচ কম। অসুবিধা: শুরুতে খরচ বেশি ও রাতে/মেঘলা দিনে উৎপাদন কম।',
    content_banglish:
      'Solar subidha: renewable, kom running cost. Osubidha: upfront cost beshi, rate output kom.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-online-shopping-guide',
    title: 'Smart Online Shopping Tips',
    category: 'everyday',
    keywords: ['choose a phone', 'save money', 'groceries', 'shopping tips', 'স্মার্ট শপিং'],
    phrases: ['how to save money on groceries', 'how to choose a phone', 'how to compare products'],
    content_en:
      'Compare price per unit/kg, check stock and seller ratings, review return/warranty rules, and verify total cost with delivery fees and active coupons.',
    content_bn:
      'প্রতি কেজি/ইউনিট দাম, স্টক, সেলার রেটিং, রিটার্ন নীতিমালা ও ডেলিভারি ফিসহ মোট খরচ মিলিয়ে নিন।',
    content_banglish:
      'Per kg dam, stock, seller rating, return policy o delivery fee shoho total dam check korun.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
  {
    doc_id: 'ref-ecommerce-how',
    title: 'How Online Marketplaces Work',
    category: 'commerce_analysis',
    keywords: ['marketplace', 'ecommerce', 'e-commerce', 'multi-vendor', 'nexhaat'],
    phrases: ['how does ecommerce work', 'what is a multi-vendor marketplace', 'what is nexhaat'],
    content_en:
      'A multi-vendor marketplace like NexHaat connects approved sellers and customers on one platform. Prices, stock, carts, payments, and order statuses are enforced server-side.',
    content_bn:
      'নেক্সহাটের মতো মাল্টি-ভেন্ডর মার্কেটপ্লেসে অনুমোদিত সেলার ও ক্রেতারা যুক্ত হন; দাম, স্টক ও অর্ডার সার্ভার থেকে নিয়ন্ত্রিত হয়।',
    content_banglish:
      'NexHaat multi-vendor marketplace-e approved seller o customer thake; dam, stock o order server-side verified.',
    source: 'NexHaat Offline Reference Knowledge Base',
    source_type: 'local_reference',
  },
];

const GENERIC_WORDS = new Set([
  'what', 'is', 'are', 'the', 'a', 'an', 'about', 'tell', 'me', 'explain',
  'how', 'why', 'who', 'when', 'where', 'does', 'do', 'can', 'you', 'ki',
  'keno', 'kivabe', 'কী', 'কি', 'কেন', 'কীভাবে', 'সম্পর্কে', 'বলো', 'বলুন',
  'and', 'or', 'of', 'in', 'on', 'to', 'for', 'with', 'vs', 'between',
]);

export function computeTextSignature(text: string): string {
  const norm = text.trim().toLowerCase().replace(/\s+/g, ' ');
  let hash = 2166136261;
  for (let i = 0; i < norm.length; i += 1) {
    hash ^= norm.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  return (hash >>> 0).toString(16).padStart(8, '0');
}

export function searchReferenceDocs(
  query: string,
  langBucket: 'en' | 'bn' | 'banglish',
  limit = 2,
  minScore = 2.8,
): Array<{
  doc_id: string;
  title: string;
  category: string;
  content: string;
  details: string;
  source: string;
  source_type: 'local_reference' | 'verified_policy';
  score: number;
}> {
  const lowered = query.trim().toLowerCase();
  if (!lowered) return [];
  const tokens = lowered
    .split(/[\s,?.!।;:()"']+/)
    .filter((t) => t.length >= 2 && !GENERIC_WORDS.has(t));
  const tokenSet = new Set(tokens);

  const scored: Array<{ score: number; doc: ReferenceDoc }> = [];
  for (const doc of OFFLINE_REFERENCE_DOCS) {
    let score = 0;
    for (const phrase of doc.phrases) {
      if (lowered.includes(phrase)) score += 8;
    }
    for (const kw of doc.keywords) {
      if (kw.includes(' ')) {
        if (lowered.includes(kw)) score += 4.5;
      } else if (kw.length <= 3 && /^[a-z0-9]+$/.test(kw)) {
        if (tokenSet.has(kw)) score += 3.5;
      } else if (/^[a-z0-9]+$/.test(kw)) {
        if (new RegExp(`\\b${kw}\\b`, 'i').test(lowered)) score += 3;
      } else if (lowered.includes(kw)) {
        score += 3;
      }
    }
    const titleLower = doc.title.toLowerCase();
    for (const tok of tokens) {
      if (tok.length >= 3 && titleLower.includes(tok)) score += 1.8;
    }
    if (score >= minScore) {
      scored.push({ score, doc });
    }
  }
  scored.sort((a, b) => b.score - a.score || a.doc.doc_id.localeCompare(b.doc.doc_id));
  return scored.slice(0, limit).map(({ score, doc }) => ({
    doc_id: doc.doc_id,
    title: doc.title,
    category: doc.category,
    content:
      langBucket === 'bn'
        ? doc.content_bn
        : langBucket === 'banglish'
          ? doc.content_banglish
          : doc.content_en,
    details:
      (langBucket === 'bn'
        ? doc.details_bn
        : langBucket === 'banglish'
          ? doc.details_banglish
          : doc.details_en) || '',
    source: doc.source,
    source_type: doc.source_type,
    score: Number(score.toFixed(2)),
  }));
}

export function getReferenceDocById(docId: string, langBucket: 'en' | 'bn' | 'banglish') {
  const doc = OFFLINE_REFERENCE_DOCS.find((d) => d.doc_id === docId);
  if (!doc) return null;
  return {
    doc_id: doc.doc_id,
    title: doc.title,
    content:
      langBucket === 'bn'
        ? doc.content_bn
        : langBucket === 'banglish'
          ? doc.content_banglish
          : doc.content_en,
    details:
      (langBucket === 'bn'
        ? doc.details_bn
        : langBucket === 'banglish'
          ? doc.details_banglish
          : doc.details_en) || '',
    source: doc.source,
    source_type: doc.source_type,
  };
}

export class OfflineContextStore {
  private readonly maxTurns = 16;
  private readonly maxSessions = 500;
  private readonly sessions = new Map<string, SessionMemoryState>();

  private key(userId: number | null, sessionId: string): string {
    const principal = userId !== null ? `user:${userId}` : 'guest';
    const cleanSession = String(sessionId || 'default').replace(/[^a-zA-Z0-9_-]/g, '').slice(0, 64) || 'default';
    return `${principal}|${cleanSession}`;
  }

  get(userId: number | null, sessionId: string): SessionMemoryState {
    const k = this.key(userId, sessionId);
    let existing = this.sessions.get(k);
    if (!existing) {
      if (this.sessions.size >= this.maxSessions) {
        const oldestKey = this.sessions.keys().next().value;
        if (oldestKey) this.sessions.delete(oldestKey);
      }
      existing = {
        turns: [],
        active_topic: null,
        last_intent: null,
        last_query_term: null,
        last_products: [],
        last_shops: [],
        last_constraints: {},
        last_knowledge_doc_id: null,
        last_answer_sig: null,
        recent_fallback_sigs: [],
        pending_clarification: null,
        updated_at: Date.now(),
      };
      this.sessions.set(k, existing);
    }
    return existing;
  }

  hydrateFromClientHistory(
    userId: number | null,
    sessionId: string,
    history: unknown,
  ): void {
    if (!Array.isArray(history) || history.length === 0) return;
    const state = this.get(userId, sessionId);
    if (state.turns.length > 0) return; // Authoritative in-session state already present
    for (const raw of history.slice(-6)) {
      if (!raw || typeof raw !== 'object') continue;
      const rec = raw as Record<string, unknown>;
      const role = rec.role === 'assistant' ? 'assistant' : rec.role === 'user' ? 'user' : null;
      const content = typeof rec.content === 'string' ? rec.content.trim().slice(0, 500) : '';
      if (!role || !content) continue;
      state.turns.push({
        role,
        content,
        language: 'en',
        intent: '',
        answer_source: role === 'user' ? 'user' : 'client_history',
        ts: Date.now(),
      });
    }
  }

  record(
    userId: number | null,
    sessionId: string,
    update: {
      userPrompt: string;
      assistantAnswer: string;
      language: string;
      intent: string;
      answerSource: string;
      answerSig: string;
      isFallback: boolean;
      topic?: string | null;
      queryTerm?: string | null;
      products?: Array<Record<string, unknown>>;
      shops?: Array<Record<string, unknown>>;
      constraints?: { max_price?: number | null; sort_by?: string | null; locations?: string[] };
      knowledgeDocId?: string | null;
      pendingClarification?: string | null;
    },
  ): void {
    const state = this.get(userId, sessionId);
    const now = Date.now();
    state.turns.push({
      role: 'user',
      content: update.userPrompt.slice(0, 800),
      language: update.language,
      intent: update.intent,
      answer_source: 'user',
      ts: now,
    });
    state.turns.push({
      role: 'assistant',
      content: update.assistantAnswer.slice(0, 800),
      language: update.language,
      intent: update.intent,
      answer_source: update.answerSource,
      ts: now,
    });
    if (state.turns.length > this.maxTurns) {
      state.turns.splice(0, state.turns.length - this.maxTurns);
    }
    if (update.topic) state.active_topic = update.topic.slice(0, 120);
    state.last_intent = update.intent;
    if (update.queryTerm) state.last_query_term = update.queryTerm.slice(0, 120);
    if (update.products && update.products.length > 0) state.last_products = update.products.slice(0, 8);
    if (update.shops && update.shops.length > 0) state.last_shops = update.shops.slice(0, 6);
    if (update.constraints) {
      state.last_constraints = {
        ...state.last_constraints,
        ...(update.constraints.max_price !== undefined && update.constraints.max_price !== null
          ? { max_price: update.constraints.max_price }
          : {}),
        ...(update.constraints.sort_by ? { sort_by: update.constraints.sort_by } : {}),
        ...(update.constraints.locations && update.constraints.locations.length > 0
          ? { locations: update.constraints.locations }
          : {}),
      };
    }
    if (update.knowledgeDocId !== undefined) state.last_knowledge_doc_id = update.knowledgeDocId;
    state.last_answer_sig = update.answerSig;
    if (update.isFallback) {
      state.recent_fallback_sigs = [...state.recent_fallback_sigs, update.answerSig].slice(-6);
    }
    state.pending_clarification = update.pendingClarification ?? null;
    state.updated_at = now;
  }

  clearSession(userId: number | null, sessionId: string): void {
    this.sessions.delete(this.key(userId, sessionId));
  }

  clearUser(userId: number): void {
    const prefix = `user:${userId}|`;
    for (const key of Array.from(this.sessions.keys())) {
      if (key.startsWith(prefix)) this.sessions.delete(key);
    }
  }
}

export const CHEAPER_FOLLOWUP_RE =
  /\b(cheaper\s+(?:alternative|alternatives|option|options|one|ones|items?|products?)|show\s+cheaper|any\s+cheaper|something\s+cheaper|lower\s+price(?:d)?|less\s+expensive|er\s+cheye\s+sosta|aro\s+kom\s+dame|kom\s+damer\s+bikalpo|sosta\s+kono)\b|এর\s*চেয়ে\s*সস্তা|আরো\s*কম\s*দামে|আরও\s*কম\s*দামে|কম\s*দামের\s*বিকল্প/i;

export const MEMORY_RECALL_RE =
  /\b(what\s+(?:did\s+we|were\s+we)\s+(?:discuss|talk\s+about)|what\s+did\s+i\s+ask(?:\s+earlier|\s+before|\s+previously)?|what\s+was\s+my\s+(?:last|previous)\s+(?:question|message)|summarize\s+(?:our|this)\s+(?:chat|conversation)|ager\s+proshno|amra\s+ki\s+niye\s+kotha)\b|আগের\s*প্রশ্ন|আমরা\s*কী\s*নিয়ে\s*কথা/i;

export const EXPLAIN_MORE_RE =
  /\b(explain\s+(?:more|again|that|this|further|in\s+detail)|tell\s+me\s+more|more\s+details?|elaborate|aro\s+bujhiye\s+bolo|aro\s+bistarito|ager\s+answer\s+ta)\b|আরো\s*বুঝিয়ে\s*বলো|আরো\s*বিস্তারিত|আগের\s*উত্তরটা|আরেকটু\s*বলো/i;

export const PRONOUN_REF_RE =
  /\b(it|that\s+one|this\s+one|this\s+item|this\s+product|that\s+item|that\s+product|them|those|these\s+items|these\s+products|eta|oita|eita)\b|এটা|ওটা|এটি|সেটি|এগুলো/i;

export const CREATIVE_WRITING_RE =
  /\b(write\s+(?:a|an|me)\s+(?:poem|poetic|story|essay|song|novel|script|email|letter)|compose\s+(?:a|an)|tell\s+me\s+a\s+(?:story|joke)|generate\s+(?:an?\s+)?(?:image|video|music|poem))\b|কবিতা\s*লেখো|গল্প\s*লেখো/i;

export const ANALYTICAL_OR_KNOWLEDGE_RE =
  /\b(what\s+is|what\s+are|who\s+is|who\s+was|where\s+is|when\s+did|capital\s+of|why\s+is|why\s+do|why\s+does|how\s+does|how\s+do|how\s+to|what\s+if|pros\s+and\s+cons|advantages\s+of|disadvantages\s+of|difference\s+between|tell\s+me\s+about|how\s+many\s+(?:continents|oceans|planets)|boiling\s+point|freezing\s+point|define\s+|kake\s+bole|rajdhani\s+ki)\b|কেন\s*হয়|কেন\s*দেখায়|কীভাবে\s*হয়|কীভাবে\s*কাজ|কাকে\s*বলে|রাজধানী\s*কী|সম্পর্কে\s*বলো/i;

export const VAGUE_SINGLE_WORDS = new Set([
  'help', 'ok', 'okay', 'check', 'show', 'find', 'price', 'cost', 'something',
  'anything', 'info', 'details', 'more', 'what', 'why', 'how', 'dao', 'dekhao',
  'dam', 'kichu', 'এটা', 'দেখাও', 'দাও', 'দাম', 'কিছু', 'সাহায্য', 'হেল্প',
]);

export function detectReferences(lowered: string, intent: string): string[] {
  const refs: string[] = [];
  if (CHEAPER_FOLLOWUP_RE.test(lowered)) refs.push('cheaper_alternative');
  if (EXPLAIN_MORE_RE.test(lowered)) refs.push('previous_answer');
  if (MEMORY_RECALL_RE.test(lowered)) refs.push('memory_recall');
  if (/\b(?:the\s+)?(?:first|1st)\b|\bprothom\s*ta\b|প্রথমটা|প্রথম\s*পণ্য/i.test(lowered)) refs.push('ordinal_1');
  if (/\b(?:the\s+)?(?:second|2nd)\b|\bditiyo\s*ta\b|দ্বিতীয়টা|দ্বিতীয়\s*পণ্য/i.test(lowered)) refs.push('ordinal_2');
  if (/\b(?:the\s+)?(?:third|3rd)\b|\btritiyo\s*ta\b|তৃতীয়টা/i.test(lowered)) refs.push('ordinal_3');
  if (PRONOUN_REF_RE.test(lowered)) {
    refs.push(intent === 'shop_query' ? 'shop_of_last_item' : 'pronoun_item');
  }
  return refs;
}

const KNOWN_PRODUCTS: Array<[string, string]> = [
  ['rice', 'rice'], ['chal', 'rice'], ['চাল', 'rice'], ['chinigura', 'rice'],
  ['oil', 'oil'], ['tel', 'oil'], ['তেল', 'oil'],
  ['onion', 'onion'], ['onions', 'onion'], ['peyaj', 'onion'], ['পেঁয়াজ', 'onion'],
  ['honey', 'honey'], ['modhu', 'honey'], ['মধু', 'honey'],
  ['doi', 'doi'], ['দই', 'doi'],
  ['fish', 'fish'], ['ilish', 'ilish'], ['ইলিশ', 'ilish'], ['মাছ', 'fish'],
  ['mango', 'mango'], ['আম', 'mango'],
  ['phone', 'phone'], ['mobile', 'phone'], ['smartphone', 'phone'], ['ফোন', 'phone'],
  ['earbuds', 'earbuds'], ['earbud', 'earbuds'], ['headphone', 'headphone'], ['হেডফোন', 'headphone'],
  ['laptop', 'laptop'], ['ল্যাপটপ', 'laptop'],
  ['shirt', 'shirt'], ['জামা', 'shirt'],
  ['shoe', 'shoe'], ['shoes', 'shoe'], ['জুতা', 'shoe'],
];

const KNOWN_LOCATIONS: Array<[string, string]> = [
  ['dhaka', 'Dhaka'], ['ঢাকা', 'Dhaka'],
  ['chattogram', 'Chattogram'], ['chittagong', 'Chattogram'], ['চট্টগ্রাম', 'Chattogram'],
  ['sylhet', 'Sylhet'], ['সিলেট', 'Sylhet'],
  ['rajshahi', 'Rajshahi'], ['রাজশাহী', 'Rajshahi'],
  ['khulna', 'Khulna'], ['খুলনা', 'Khulna'],
  ['mirpur', 'Mirpur'], ['মিরপুর', 'Mirpur'],
  ['uttara', 'Uttara'], ['উত্তরা', 'Uttara'],
  ['dhanmondi', 'Dhanmondi'], ['ধানমন্ডি', 'Dhanmondi'],
];

export function extractStructuredEntities(
  lowered: string,
  maxPrice: number | null,
  orderNumber: string | null,
): StructuredEntities {
  const products: string[] = [];
  for (const [kw, canonical] of KNOWN_PRODUCTS) {
    const hit = /^[a-z]+$/.test(kw)
      ? new RegExp(`\\b${kw}\\b`, 'i').test(lowered)
      : lowered.includes(kw);
    if (hit && !products.includes(canonical)) products.push(canonical);
  }
  const locations: string[] = [];
  for (const [kw, canonical] of KNOWN_LOCATIONS) {
    const hit = /^[a-z]+$/.test(kw)
      ? new RegExp(`\\b${kw}\\b`, 'i').test(lowered)
      : lowered.includes(kw);
    if (hit && !locations.includes(canonical)) locations.push(canonical);
  }
  const brands = ['dinajpur heritage', 'nexpulse', 'nexhaat', 'deshi farm', 'gouripur'].filter((b) =>
    lowered.includes(b),
  );
  const quantities: Array<{ amount: string; unit: string }> = [];
  const qtyRe = /\b(\d+(?:\.\d+)?)\s*(kg|g|gm|gram|l|ltr|liter|ml|pcs|pc|pack|box|dozen|কেজি|গ্রাম|লিটার|পিস)\b/gi;
  let m: RegExpExecArray | null;
  while ((m = qtyRe.exec(lowered)) !== null) {
    quantities.push({ amount: m[1], unit: m[2].toLowerCase() });
  }
  const delivery_preferences: string[] = [];
  if (/\bcod\b|cash on delivery|ক্যাশ অন ডেলিভারি/i.test(lowered)) delivery_preferences.push('cod');
  if (/\bexpress\b|same day|দ্রুত/i.test(lowered)) delivery_preferences.push('express');
  if (/\bhome delivery\b|হোম ডেলিভারি/i.test(lowered)) delivery_preferences.push('home_delivery');
  const timeframes: string[] = [];
  if (/\btoday\b|\bajke\b|আজ/i.test(lowered)) timeframes.push('today');
  if (/\btomorrow\b|আগামীকাল/i.test(lowered)) timeframes.push('tomorrow');
  if (/\bthis week\b|এই সপ্তাহ/i.test(lowered)) timeframes.push('this_week');

  return {
    max_price: maxPrice,
    order_number: orderNumber,
    products,
    locations,
    brands,
    quantities,
    delivery_preferences,
    timeframes,
  };
}

export function validateAnswerQuality(params: {
  answer: string;
  langBucket: 'en' | 'bn' | 'banglish';
  answerSource: string;
  handledOffline: boolean;
  references: string[];
  contextUsed: boolean;
  previousFallbackSigs: string[];
}): QualityValidation {
  const issues: string[] = [];
  const sig = computeTextSignature(params.answer);

  let langOk = true;
  if (params.langBucket === 'bn' && params.answer) {
    const hasBn = /[\u0980-\u09ff]/.test(params.answer);
    if (!hasBn && !['local_deterministic', 'local_translation'].includes(params.answerSource)) {
      langOk = false;
      issues.push('language_mismatch_expected_bn');
    }
  }

  const unsupported =
    /\b(guaranteed profit|i have placed your order|payment succeeded|i charged your card|i deleted your account)\b/i.test(
      params.answer,
    );
  if (unsupported) issues.push('unsupported_transactional_claim');

  const needsContext = params.references.some((r) =>
    ['cheaper_alternative', 'shop_of_last_item', 'previous_answer', 'memory_recall'].includes(r),
  );
  const contextOk = !needsContext || params.contextUsed || params.answerSource === 'clarification';
  if (!contextOk) issues.push('unresolved_reference_missing_context');

  const isFallback =
    params.answerSource === 'local_fallback' ||
    params.answerSource === 'offline_limitation' ||
    !params.handledOffline;
  const repeatedFallback = isFallback && params.previousFallbackSigs.includes(sig);
  if (repeatedFallback) issues.push('repetitive_fallback_detected');

  const relevanceOk = params.answer.trim().length > 0 && !unsupported;
  return {
    passed: relevanceOk && langOk && !repeatedFallback,
    relevance_ok: relevanceOk,
    language_matched: langOk,
    context_ok: contextOk,
    no_unsupported_claims: !unsupported,
    repeated_fallback: repeatedFallback,
    answer_signature: sig,
    issues,
  };
}

export function buildHonestLimitationReply(params: {
  prompt: string;
  langBucket: 'en' | 'bn' | 'banglish';
  topicHint: string;
  seenFallbackCount: number;
  isCreative: boolean;
  allowOnlineFallback: boolean;
  onlineConfigured: boolean;
}): string {
  const subject = params.topicHint ? `"${params.topicHint}"` : `"${params.prompt.slice(0, 50)}"`;
  if (params.isCreative) {
    if (params.langBucket === 'bn') {
      return `${subject}-এর মতো সৃজনশীল লেখা তৈরির জন্য লোকাল LLM বা অনুমোদিত অনলাইন AI প্রয়োজন। বর্তমানে লোকাল LLM লোড নেই; চাইলে পণ্য, দোকান, অর্ডার বা রেফারেন্স প্রশ্ন করতে পারেন।`;
    }
    if (params.langBucket === 'banglish') {
      return `${subject} er moto creative lekhar jonno local LLM ba online AI dorkar. Local LLM loaded nei; product, dokan, order ba reference proshno korte paren.`;
    }
    const status = !params.allowOnlineFallback
      ? 'Online fallback is disabled by your setting.'
      : !params.onlineConfigured
        ? 'No online AI provider is currently configured.'
        : 'You can switch to online mode for this.';
    return `Creative writing requests like ${subject} require a generative LLM, and no local LLM is installed here. ${status} Offline, I can answer marketplace queries, calculate discounts, and look up curated reference topics.`;
  }
  if (params.seenFallbackCount >= 1) {
    if (params.langBucket === 'bn') {
      return `দুঃখিত, ${subject} সম্পর্কে আমার অফলাইন রেফারেন্স ভান্ডারে তথ্য নেই (এবং লোকাল LLM সক্রিয় নেই)। প্রশ্নটি অন্যভাবে লিখুন অথবা পণ্য, দোকান, অর্ডার বা হিসাব-নিকাশ জিজ্ঞেস করুন।`;
    }
    if (params.langBucket === 'banglish') {
      return `Dukkhito, ${subject} niye offline reference base-e tothyo nei (local LLM-o nei). Onno bhabe likhun ba product/dokan/order/math jiggesh korun.`;
    }
    return `I still don't have a curated offline reference entry for ${subject}, and no local LLM is loaded. Try rephrasing with a narrower keyword (science, Bangladesh, AI, or a product name), or use online mode when available.`;
  }
  if (params.langBucket === 'bn') {
    return `${subject} সম্পর্কে আমার বর্তমান অফলাইন রেফারেন্সে সরাসরি তথ্য নেই। লোকাল LLM ইনস্টল না থাকায় অনুমান করে উত্তর দিচ্ছি না। আপনি পণ্য, বাজেট, দোকান, অর্ডার বা বাংলাদেশ/বিজ্ঞান/AI সংক্রান্ত প্রশ্ন করতে পারেন।`;
  }
  if (params.langBucket === 'banglish') {
    return `${subject} niye amar offline reference database-e shorashori tothyo nei, ebong local LLM load nei tai onuman kore uttor dicchi na. Product, budget, dokan, order ba Bangladesh/science/AI niye jiggesh korun.`;
  }
  return `I don't have a curated offline reference entry for ${subject}, and no local LLM is currently installed, so I won't guess. Ask me about NexHaat products, shops, orders, discount math, or topics like Bangladesh, science, AI, and technology.`;
}
