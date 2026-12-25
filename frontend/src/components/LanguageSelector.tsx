import { LOCALES, useLocale } from "../state/LocaleProvider";

export function LanguageSelector({ className = "" }: { className?: string }) {
  const { locale, setLocale } = useLocale();

  return (
    <select
      className={`language-selector ${className}`.trim()}
      aria-label="Language"
      data-no-translate
      value={locale}
      onChange={(event) => setLocale(event.target.value as typeof locale)}
    >
      {LOCALES.map((option) => (
        <option key={option.value} value={option.value}>
          {option.label}
        </option>
      ))}
    </select>
  );
}
