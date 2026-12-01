import { useTheme } from "../state/ThemeProvider";
import { LanguageSelector } from "./LanguageSelector";

const THEME_LABEL = { system: "auto", light: "light", dark: "dark" } as const;

export function AuthAppearanceControl() {
  const { choice, cycle } = useTheme();

  return (
    <div className="auth-theme-control">
      <span>APPEARANCE</span>
      <LanguageSelector className="auth-language-selector" />
      <button
        type="button"
        className="auth-theme-button"
        onClick={cycle}
        aria-label={`Theme: ${THEME_LABEL[choice]}. Change theme`}
      >
        {THEME_LABEL[choice]}
      </button>
    </div>
  );
}
