import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { readJson, writeJson } from "../lib/storage";

export type Locale = "en" | "hi" | "gu" | "mr" | "pa";

export const LOCALES: readonly { value: Locale; label: string }[] = [
  { value: "en", label: "English" },
  { value: "hi", label: "हिन्दी" },
  { value: "gu", label: "ગુજરાતી" },
  { value: "mr", label: "मराठी" },
  { value: "pa", label: "ਪੰਜਾਬੀ" },
];

const STORAGE_KEY = "of_locale";
const TRANSLATION_ROWS: readonly [string, string, string, string, string][] = [
  ["language", "भाषा", "ભાષા", "भाषा", "ਭਾਸ਼ਾ"],
  ["skip to content", "मुख्य सामग्री पर जाएं", "મુખ્ય સામગ્રી પર જાઓ", "मुख्य मजकुराकडे जा", "ਮੁੱਖ ਸਮੱਗਰੀ 'ਤੇ ਜਾਓ"],
  ["main", "मुख्य", "મુખ્ય", "मुख्य", "ਮੁੱਖ"],
  ["theme: auto", "थीम: स्वचालित", "થીમ: સ્વચાલિત", "थीम: स्वयंचलित", "ਥੀਮ: ਆਟੋ"],
  ["theme: light", "थीम: हल्की", "થીમ: હળવી", "थीम: हलकी", "ਥੀਮ: ਹਲਕੀ"],
  ["theme: dark", "थीम: गहरी", "થીમ: ઘેરી", "थीम: गडद", "ਥੀਮ: ਗੂੜ੍ਹੀ"],
  ["change theme", "थीम बदलें", "થીમ બદલો", "थीम बदला", "ਥੀਮ ਬਦਲੋ"],
  ["appearance", "दिखावट", "દેખાવ", "दिसणे", "ਦਿੱਖ"],
  ["auto", "स्वचालित", "સ્વચાલિત", "स्वयंचलित", "ਆਟੋ"],
  ["light", "हल्का", "હળવું", "हलका", "ਹਲਕਾ"],
  ["dark", "गहरा", "ઘેરો", "गडद", "ਗੂੜ੍ਹਾ"],
  ["dashboard", "डैशबोर्ड", "ડેશબોર્ડ", "डॅशबोर्ड", "ਡੈਸ਼ਬੋਰਡ"],
  ["admins", "व्यवस्थापक", "એડમિન", "प्रशासक", "ਐਡਮਿਨ"],
  ["drivers", "ड्राइवर", "ડ્રાઇવર", "चालक", "ਡਰਾਈਵਰ"],
  ["live deliveries", "चल रही डिलीवरी", "ચાલુ ડિલિવરી", "सुरू असलेल्या डिलिव्हरी", "ਚੱਲ ਰਹੀਆਂ ਡਿਲੀਵਰੀਆਂ"],
  ["completed deliveries", "पूरी हुई डिलीवरी", "પૂર્ણ થયેલી ડિલિવરી", "पूर्ण झालेल्या डिलिव्हरी", "ਪੂਰੀਆਂ ਹੋਈਆਂ ਡਿਲੀਵਰੀਆਂ"],
  ["pending / cancelled", "लंबित / रद्द", "બાકી / રદ", "प्रलंबित / रद्द", "ਬਕਾਇਆ / ਰੱਦ"],
  ["reports and challenges", "रिपोर्ट और चुनौतियां", "અહેવાલો અને પડકારો", "अहवाल आणि आव्हाने", "ਰਿਪੋਰਟਾਂ ਅਤੇ ਚੁਣੌਤੀਆਂ"],
  ["company profile", "कंपनी प्रोफ़ाइल", "કંપની પ્રોફાઇલ", "कंपनी प्रोफाइल", "ਕੰਪਨੀ ਪ੍ਰੋਫ਼ਾਈਲ"],
  ["branding request", "ब्रांडिंग अनुरोध", "બ્રાન્ડિંગ વિનંતી", "ब्रँडिंग विनंती", "ਬ੍ਰਾਂਡਿੰਗ ਬੇਨਤੀ"],
  ["subscription", "सदस्यता", "સબ્સ્ક્રિપ્શન", "सदस्यता", "ਗਾਹਕੀ"],
  ["profile", "प्रोफ़ाइल", "પ્રોફાઇલ", "प्रोफाइल", "ਪ੍ਰੋਫ਼ਾਈਲ"],
  ["settings", "सेटिंग्स", "સેટિંગ્સ", "सेटिंग्ज", "ਸੈਟਿੰਗਾਂ"],
  ["assigned drivers", "नियुक्त ड्राइवर", "સોંપાયેલા ડ્રાઇવર", "नियुक्त चालक", "ਨਿਯੁਕਤ ਡਰਾਈਵਰ"],
  ["driver requests", "ड्राइवर अनुरोध", "ડ્રાઇવર વિનંતીઓ", "चालक विनंत्या", "ਡਰਾਈਵਰ ਬੇਨਤੀਆਂ"],
  ["delivery proof review", "डिलीवरी प्रमाण की समीक्षा", "ડિલિવરી પુરાવાની સમીક્ષા", "डिलिव्हरी पुराव्याचे पुनरावलोकन", "ਡਿਲੀਵਰੀ ਸਬੂਤ ਦੀ ਸਮੀਖਿਆ"],
  ["fleet", "वाहन बेड़ा", "વાહન કાફલો", "वाहन ताफा", "ਵਾਹਨ ਬੇੜਾ"],
  ["driver portal", "ड्राइवर पोर्टल", "ડ્રાઇવર પોર્ટલ", "चालक पोर्टल", "ਡਰਾਈਵਰ ਪੋਰਟਲ"],
  ["driver rest", "ड्राइवर विश्राम", "ડ્રાઇવર આરામ", "चालक विश्रांती", "ਡਰਾਈਵਰ ਆਰਾਮ"],
  ["strikes and challenges", "स्ट्राइक और चुनौतियां", "સ્ટ્રાઇક અને પડકારો", "स्ट्राइक आणि आव्हाने", "ਸਟ੍ਰਾਈਕ ਅਤੇ ਚੁਣੌਤੀਆਂ"],
  ["ui requests", "UI अनुरोध", "UI વિનંતીઓ", "UI विनंत्या", "UI ਬੇਨਤੀਆਂ"],
  ["admin profile", "व्यवस्थापक प्रोफ़ाइल", "એડમિન પ્રોફાઇલ", "प्रशासक प्रोफाइल", "ਐਡਮਿਨ ਪ੍ਰੋਫ਼ਾਈਲ"],
  ["cargo matching", "माल मिलान", "માલ મેળવણી", "माल जुळवणी", "ਮਾਲ ਮਿਲਾਨ"],
  ["compare", "तुलना करें", "તુલના કરો", "तुलना करा", "ਤੁਲਨਾ ਕਰੋ"],
  ["add new shipment", "नई खेप जोड़ें", "નવો માલસામાન ઉમેરો", "नवीन मालवाहतूक जोडा", "ਨਵੀਂ ਖੇਪ ਜੋੜੋ"],
  ["live shipments", "चल रही खेप", "ચાલુ માલસામાન", "सुरू असलेली मालवाहतूक", "ਚੱਲ ਰਹੀਆਂ ਖੇਪਾਂ"],
  ["past shipments", "पिछली खेप", "જૂનો માલસામાન", "मागील मालवाहतूक", "ਪਿਛਲੀਆਂ ਖੇਪਾਂ"],
  ["reports", "रिपोर्ट", "અહેવાલો", "अहवाल", "ਰਿਪੋਰਟਾਂ"],
  ["sign out", "साइन आउट", "સાઇન આઉટ", "साइन आउट", "ਸਾਈਨ ਆਉਟ"],
  ["sign in", "साइन इन", "સાઇન ઇન", "साइन इन", "ਸਾਈਨ ਇਨ"],
  ["get started", "शुरू करें", "શરૂ કરો", "सुरू करा", "ਸ਼ੁਰੂ ਕਰੋ"],
  ["create an account", "खाता बनाएं", "ખાતું બનાવો", "खाते तयार करा", "ਖਾਤਾ ਬਣਾਓ"],
  ["explore optifreight", "OptiFreight देखें", "OptiFreight જુઓ", "OptiFreight पाहा", "OptiFreight ਵੇਖੋ"],
  ["open live shipments", "चल रही खेप खोलें", "ચાલુ માલસામાન ખોલો", "सुरू असलेली मालवाहतूक उघडा", "ਚੱਲ ਰਹੀਆਂ ਖੇਪਾਂ ਖੋਲ੍ਹੋ"],
  ["open past shipments", "पिछली खेप खोलें", "જૂનો માલસામાન ખોલો", "मागील मालवाहतूक उघडा", "ਪਿਛਲੀਆਂ ਖੇਪਾਂ ਖੋਲ੍ਹੋ"],
  ["open reports", "रिपोर्ट खोलें", "અહેવાલો ખોલો", "अहवाल उघडा", "ਰਿਪੋਰਟਾਂ ਖੋਲ੍ਹੋ"],
  ["save", "सहेजें", "સાચવો", "जतन करा", "ਸੇਵ ਕਰੋ"],
  ["cancel", "रद्द करें", "રદ કરો", "रद्द करा", "ਰੱਦ ਕਰੋ"],
  ["delete", "हटाएं", "કાઢી નાખો", "हटवा", "ਮਿਟਾਓ"],
  ["edit", "बदलें", "ફેરફાર કરો", "संपादित करा", "ਸੋਧੋ"],
  ["back", "वापस", "પાછા", "मागे", "ਵਾਪਸ"],
  ["search", "खोजें", "શોધો", "शोधा", "ਖੋਜੋ"],
  ["loading", "लोड हो रहा है", "લોડ થઈ રહ્યું છે", "लोड होत आहे", "ਲੋਡ ਹੋ ਰਿਹਾ ਹੈ"],
  ["refresh", "रीफ़्रेश करें", "રીફ્રેશ કરો", "रीफ्रेश करा", "ਤਾਜ਼ਾ ਕਰੋ"],
  ["submit", "जमा करें", "સબમિટ કરો", "सबमिट करा", "ਜਮ੍ਹਾਂ ਕਰੋ"],
  ["continue", "जारी रखें", "ચાલુ રાખો", "पुढे सुरू ठेवा", "ਜਾਰੀ ਰੱਖੋ"],
  ["close", "बंद करें", "બંધ કરો", "बंद करा", "ਬੰਦ ਕਰੋ"],
  ["view", "देखें", "જુઓ", "पहा", "ਵੇਖੋ"],
  ["open profile", "प्रोफ़ाइल खोलें", "પ્રોફાઇલ ખોલો", "प्रोफाइल उघडा", "ਪ੍ਰੋਫ਼ਾਈਲ ਖੋਲ੍ਹੋ"],
  ["open shipment", "खेप खोलें", "માલસામાન ખોલો", "मालवाहतूक उघडा", "ਖੇਪ ਖੋਲ੍ਹੋ"],
  ["open delivery", "डिलीवरी खोलें", "ડિલિવરી ખોલો", "डिलिव्हरी उघडा", "ਡਿਲੀਵਰੀ ਖੋਲ੍ਹੋ"],
  ["client portal", "ग्राहक पोर्टल", "ગ્રાહક પોર્ટલ", "ग्राहक पोर्टल", "ਗਾਹਕ ਪੋਰਟਲ"],
  ["company owner portal", "कंपनी मालिक पोर्टल", "કંપની માલિક પોર્ટલ", "कंपनी मालक पोर्टल", "ਕੰਪਨੀ ਮਾਲਕ ਪੋਰਟਲ"],
  ["company admin portal", "कंपनी व्यवस्थापक पोर्टल", "કંપની એડમિન પોર્ટલ", "कंपनी प्रशासक पोर्टल", "ਕੰਪਨੀ ਐਡਮਿਨ ਪੋਰਟਲ"],
  ["platform owner", "प्लेटफ़ॉर्म मालिक", "પ્લેટફોર્મ માલિક", "प्लॅटफॉर्म मालक", "ਪਲੇਟਫਾਰਮ ਮਾਲਕ"],
  ["delivery proof", "डिलीवरी प्रमाण", "ડિલિવરીનો પુરાવો", "डिलिव्हरीचा पुरावा", "ਡਿਲੀਵਰੀ ਦਾ ਸਬੂਤ"],
  ["shipments", "खेप", "માલસામાન", "मालवाहतूक", "ਖੇਪਾਂ"],
  ["approve", "स्वीकृत करें", "મંજૂર કરો", "मंजूर करा", "ਮਨਜ਼ੂਰ ਕਰੋ"],
  ["reject", "अस्वीकार करें", "નકારો", "नाकारा", "ਰੱਦ ਕਰੋ"],
  ["find cargo", "माल खोजें", "માલ શોધો", "माल शोधा", "ਮਾਲ ਲੱਭੋ"],
  ["my assignments", "मेरे काम", "મારી સોંપણીઓ", "माझी कामे", "ਮੇਰੇ ਕੰਮ"],
  ["rest and stop log", "विश्राम और ठहराव लॉग", "આરામ અને વિરામ લોગ", "विश्रांती आणि थांबा नोंद", "ਆਰਾਮ ਅਤੇ ਰੁਕਣ ਦਾ ਲੌਗ"],
  ["challenge a strike", "स्ट्राइक को चुनौती दें", "સ્ટ્રાઇકને પડકારો", "स्ट्राइकला आव्हान द्या", "ਸਟ੍ਰਾਈਕ ਨੂੰ ਚੁਣੌਤੀ ਦਿਓ"],
  ["profiles and enforcement", "प्रोफ़ाइल और प्रवर्तन", "પ્રોફાઇલ અને અમલીકરણ", "प्रोफाइल आणि अंमलबजावणी", "ਪ੍ਰੋਫ਼ਾਈਲ ਅਤੇ ਲਾਗੂਕਰਨ"],
  ["company dashboard", "कंपनी डैशबोर्ड", "કંપની ડેશબોર્ડ", "कंपनी डॅशबोर्ड", "ਕੰਪਨੀ ਡੈਸ਼ਬੋਰਡ"],
  ["operations dashboard", "संचालन डैशबोर्ड", "કાર્યસંચાલન ડેશબોર્ડ", "कामकाज डॅशबोर्ड", "ਕਾਰਜ ਡੈਸ਼ਬੋਰਡ"],
  ["shipment details", "खेप का विवरण", "માલસામાનની વિગતો", "मालवाहतुकीचा तपशील", "ਖੇਪ ਦੇ ਵੇਰਵੇ"],
  ["delivery details", "डिलीवरी का विवरण", "ડિલિવરીની વિગતો", "डिलिव्हरीचा तपशील", "ਡਿਲੀਵਰੀ ਦੇ ਵੇਰਵੇ"],
  ["subscription plans", "सदस्यता योजनाएं", "સબ્સ્ક્રિપ્શન યોજનાઓ", "सदस्यता योजना", "ਗਾਹਕੀ ਯੋਜਨਾਵਾਂ"],
  ["costs, look, and data", "लागत, रूप और डेटा", "ખર્ચ, દેખાવ અને ડેટા", "खर्च, रूप आणि डेटा", "ਖਰਚੇ, ਦਿੱਖ ਅਤੇ ਡਾਟਾ"],
  ["your profile", "आपकी प्रोफ़ाइल", "તમારી પ્રોફાઇલ", "तुमची प्रोफाइल", "ਤੁਹਾਡੀ ਪ੍ਰੋਫ਼ਾਈਲ"],
  ["client profile", "ग्राहक प्रोफ़ाइल", "ગ્રાહક પ્રોફાઇલ", "ग्राहक प्रोफाइल", "ਗਾਹਕ ਪ੍ਰੋਫ਼ਾਈਲ"],
  ["companies", "कंपनियां", "કંપનીઓ", "कंपन्या", "ਕੰਪਨੀਆਂ"],
  ["clients", "ग्राहक", "ગ્રાહકો", "ग्राहक", "ਗਾਹਕ"],
  ["company requests", "कंपनी अनुरोध", "કંપની વિનંતીઓ", "कंपनी विनंत्या", "ਕੰਪਨੀ ਬੇਨਤੀਆਂ"],
  ["company oversight", "कंपनी निगरानी", "કંપની દેખરેખ", "कंपनी देखरेख", "ਕੰਪਨੀ ਨਿਗਰਾਨੀ"],
  ["organization profile", "संस्था प्रोफ़ाइल", "સંસ્થાની પ્રોફાઇલ", "संस्थेची प्रोफाइल", "ਸੰਸਥਾ ਪ੍ਰੋਫ਼ਾਈਲ"],
  ["administrator profile", "व्यवस्थापक प्रोफ़ाइल", "એડમિનિસ્ટ્રેટર પ્રોફાઇલ", "प्रशासक प्रोफाइल", "ਪ੍ਰਸ਼ਾਸਕ ਪ੍ਰੋਫ਼ਾਈਲ"],
  ["delivery verification", "डिलीवरी सत्यापन", "ડિલિવરી ચકાસણી", "डिलिव्हरी पडताळणी", "ਡਿਲੀਵਰੀ ਤਸਦੀਕ"],
  ["interface customization", "इंटरफ़ेस अनुकूलन", "ઇન્ટરફેસ કસ્ટમાઇઝેશન", "इंटरफेस सानुकूलन", "ਇੰਟਰਫੇਸ ਅਨੁਕੂਲਤਾ"],
  ["ui customization review", "UI अनुकूलन समीक्षा", "UI કસ્ટમાઇઝેશન સમીક્ષા", "UI सानुकूलन पुनरावलोकन", "UI ਅਨੁਕੂਲਤਾ ਸਮੀਖਿਆ"],
  ["platform owner dashboard", "प्लेटफ़ॉर्म मालिक डैशबोर्ड", "પ્લેટફોર્મ માલિક ડેશબોર્ડ", "प्लॅटफॉर्म मालक डॅशबोर्ड", "ਪਲੇਟਫਾਰਮ ਮਾਲਕ ਡੈਸ਼ਬੋਰਡ"],
  ["actionable notifications", "कार्रवाई योग्य सूचनाएं", "કાર્ય કરી શકાય તેવી સૂચનાઓ", "कृती करण्यायोग्य सूचना", "ਕਾਰਵਾਈਯੋਗ ਸੂਚਨਾਵਾਂ"],
  ["jobs you accepted", "आपके स्वीकार किए गए काम", "તમે સ્વીકારેલા કામ", "तुम्ही स्वीकारलेली कामे", "ਤੁਹਾਡੇ ਮਨਜ਼ੂਰ ਕੀਤੇ ਕੰਮ"],
  ["side by side", "साथ-साथ तुलना", "સાથે સરખામણી", "बाजूबाजूने तुलना", "ਨਾਲ-ਨਾਲ ਤੁਲਨਾ"],
  ["new here?", "यहां नए हैं?", "અહીં નવા છો?", "इथे नवीन आहात?", "ਇੱਥੇ ਨਵੇਂ ਹੋ?"],
  ["sign out (", "साइन आउट (", "સાઇન આઉટ (", "साइन आउट (", "ਸਾਈਨ ਆਉਟ ("],
  ["make the miles you already drive", "आपकी रोज़ की यात्रा को", "તમારી રોજની મુસાફરીને", "तुमच्या रोजच्या प्रवासाला", "ਤੁਹਾਡੀ ਰੋਜ਼ ਦੀ ਯਾਤਰਾ ਨੂੰ"],
  ["work harder.", "और फायदेमंद बनाएं।", "વધુ ફાયદાકારક બનાવો.", "अधिक फायदेशीर बनवा.", "ਹੋਰ ਲਾਹੇਵੰਦ ਬਣਾਓ।"],
];

const translations = new Map(
  TRANSLATION_ROWS.map(([english, hindi, gujarati, marathi, punjabi]) => [
    english,
    { hi: hindi, gu: gujarati, mr: marathi, pa: punjabi },
  ]),
);

type TrackedValue = { original: string; applied: string };

interface LocaleContextValue {
  locale: Locale;
  setLocale: (locale: Locale) => void;
}

const LocaleContext = createContext<LocaleContextValue | null>(null);

function isLocale(value: unknown): value is Locale {
  return typeof value === "string" && LOCALES.some((locale) => locale.value === value);
}

function localize(value: string, locale: Locale): string {
  const trimmed = value.trim();
  const row = translations.get(trimmed.toLocaleLowerCase("en"));
  if (!row || locale === "en") return value;
  const start = value.indexOf(trimmed);
  return `${value.slice(0, start)}${row[locale]}${value.slice(start + trimmed.length)}`;
}

export function LocaleProvider({ children }: { children: ReactNode }) {
  const trackedText = useRef(new WeakMap<Text, TrackedValue>());
  const trackedAttributes = useRef(new WeakMap<Element, Map<string, TrackedValue>>());
  const [locale, setLocaleState] = useState<Locale>(() => {
    const stored = readJson<unknown>(STORAGE_KEY, "en");
    return isLocale(stored) ? stored : "en";
  });

  const setLocale = useCallback((nextLocale: Locale) => {
    setLocaleState(nextLocale);
    writeJson(STORAGE_KEY, nextLocale);
  }, []);

  useEffect(() => {
    document.documentElement.lang = locale;
    if (!document.body) return;

    const translatableAttributes = ["aria-label", "placeholder", "title"];

    const translateText = (node: Text) => {
      const current = node.nodeValue ?? "";
      let state = trackedText.current.get(node);
      if (!state || current !== state.applied) {
        state = { original: current, applied: current };
        trackedText.current.set(node, state);
      }
      const next = localize(state.original, locale);
      if (current !== next) {
        state.applied = next;
        node.nodeValue = next;
      }
    };

    const translateElement = (element: Element) => {
      if (element.hasAttribute("data-no-translate")) return;
      let attributes = trackedAttributes.current.get(element);
      if (!attributes) {
        attributes = new Map();
        trackedAttributes.current.set(element, attributes);
      }
      for (const name of translatableAttributes) {
        const current = element.getAttribute(name);
        if (current == null) continue;
        let state = attributes.get(name);
        if (!state || current !== state.applied) {
          state = { original: current, applied: current };
          attributes.set(name, state);
        }
        const next = localize(state.original, locale);
        if (current !== next) {
          state.applied = next;
          element.setAttribute(name, next);
        }
      }
    };

    const translateSubtree = (root: Node) => {
      if (root instanceof Text) {
        if (!root.parentElement?.closest("[data-no-translate]")) translateText(root);
        return;
      }
      if (root instanceof Element) {
        translateElement(root);
        if (root.closest("[data-no-translate]")) return;
      }
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
      let node = walker.nextNode();
      while (node) {
        if (!node.parentElement?.closest("[data-no-translate]")) translateText(node as Text);
        node = walker.nextNode();
      }
      if (root instanceof Element) {
        root.querySelectorAll("*").forEach(translateElement);
      }
    };

    translateSubtree(document.body);
    const observer = new MutationObserver((mutations) => {
      for (const mutation of mutations) {
        if (mutation.type === "characterData" && mutation.target instanceof Text) {
          translateText(mutation.target);
        } else if (mutation.type === "attributes" && mutation.target instanceof Element) {
          translateElement(mutation.target);
        } else {
          mutation.addedNodes.forEach(translateSubtree);
        }
      }
    });
    observer.observe(document.body, {
      attributes: true,
      attributeFilter: translatableAttributes,
      characterData: true,
      childList: true,
      subtree: true,
    });
    return () => observer.disconnect();
  }, [locale]);

  const value = useMemo(() => ({ locale, setLocale }), [locale, setLocale]);
  return <LocaleContext.Provider value={value}>{children}</LocaleContext.Provider>;
}

export function useLocale(): LocaleContextValue {
  const value = useContext(LocaleContext);
  if (!value) throw new Error("useLocale must be used inside LocaleProvider");
  return value;
}
