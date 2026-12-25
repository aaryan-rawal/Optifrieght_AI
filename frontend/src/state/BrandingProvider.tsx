import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { readJson, writeJson } from "../lib/storage";

const KEY = "of_branding";

export interface BrandingSettings {
  organizationName: string;
  tagline: string;
  brandColor: string;
  logoDataUrl: string | null;
  surfaceColor: string;
  inkColor: string;
  backgroundColor: string;
  radius: number;
  radiusLarge: number;
  headerHeight: number;
  cardPadding: number;
  fontScale: number;
  compact: boolean;
  density: "comfortable" | "compact";
  headerStyle: "brand" | "minimal" | "manifest";
}

const DEFAULTS: BrandingSettings = {
  organizationName: "OptiFreight AI",
  tagline: "backhaul matching",
  brandColor: "",
  logoDataUrl: null,
  surfaceColor: "",
  inkColor: "",
  backgroundColor: "",
  radius: 6,
  radiusLarge: 10,
  headerHeight: 56,
  cardPadding: 16,
  fontScale: 100,
  compact: false,
  density: "comfortable",
  headerStyle: "brand",
};

interface BrandingValue {
  settings: BrandingSettings;
  error: string;
  save: (settings: BrandingSettings) => void;
  reset: () => void;
}

const BrandingContext = createContext<BrandingValue | null>(null);

function foregroundFor(hex: string): string {
  const channels = hex.slice(1).match(/.{2}/g)?.map((channel) => parseInt(channel, 16) / 255);
  if (!channels || channels.length !== 3 || channels.some((channel) => !Number.isFinite(channel))) return "#ffffff";
  const luminance = channels
    .map((channel) => (channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4))
    .reduce((sum, channel, index) => sum + channel * [0.2126, 0.7152, 0.0722][index], 0);
  return luminance > 0.42 ? "#14213d" : "#ffffff";
}

export function BrandingProvider({ children }: { children: ReactNode }) {
  const { user, token } = useAuth();
  const key = `${KEY}_${user?.id ?? "guest"}`;
  const [localSettings, setLocalSettings] = useState<BrandingSettings>(() => ({
    ...DEFAULTS,
    ...readJson<Partial<BrandingSettings>>(key, {}),
  }));
  const [companyBranding, setCompanyBranding] = useState<{
    userId: string;
    website_name: string | null;
    website_logo_data_url: string | null;
  } | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setLocalSettings({ ...DEFAULTS, ...readJson<Partial<BrandingSettings>>(key, {}) });
  }, [key]);

  useEffect(() => {
    let active = true;
    setCompanyBranding(null);
    setError("");
    if (
      api.mode !== "http"
      || !token
      || !user?.id
      || !user.organization_id
      || !["organization_owner", "organization_admin", "organization_manager", "organization_staff", "driver"].includes(user.role)
    ) {
      return () => { active = false; };
    }
    const refresh = async () => {
      try {
        const branding = await api.getCompanyBranding(token);
        if (active) {
          setCompanyBranding({ userId: user.id, ...branding });
          setError("");
        }
      } catch (cause) {
        if (active) {
          setCompanyBranding(null);
          setError(cause instanceof Error ? cause.message : "Approved company branding could not be loaded.");
        }
      }
    };
    const refreshWhenVisible = () => {
      if (!document.hidden) void refresh();
    };
    void refresh();
    window.addEventListener("focus", refreshWhenVisible);
    document.addEventListener("visibilitychange", refreshWhenVisible);
    const timer = window.setInterval(refreshWhenVisible, 30_000);
    return () => {
      active = false;
      window.removeEventListener("focus", refreshWhenVisible);
      document.removeEventListener("visibilitychange", refreshWhenVisible);
      window.clearInterval(timer);
    };
  }, [token, user?.id, user?.organization_id, user?.role]);

  useEffect(() => {
    if (localSettings.brandColor) {
      document.documentElement.style.setProperty("--accent", localSettings.brandColor);
      document.documentElement.style.setProperty("--accent-ink", foregroundFor(localSettings.brandColor));
    } else {
      document.documentElement.style.removeProperty("--accent");
      document.documentElement.style.removeProperty("--accent-ink");
    }
    const cssValues: Record<string, string | null> = {
      "--surface": localSettings.surfaceColor || null,
      "--ink": localSettings.inkColor || null,
      "--bg": localSettings.backgroundColor || null,
      "--radius": `${localSettings.radius}px`,
      "--radius-lg": `${localSettings.radiusLarge}px`,
      "--header-h": `${localSettings.headerHeight}px`,
      "--space-4": `${localSettings.cardPadding}px`,
      "--ui-scale": `${localSettings.fontScale}%`,
    };
    for (const [property, value] of Object.entries(cssValues)) {
      if (value) document.documentElement.style.setProperty(property, value);
      else document.documentElement.style.removeProperty(property);
    }
    document.documentElement.dataset.density = localSettings.density;
    document.documentElement.dataset.headerStyle = localSettings.headerStyle;
    document.documentElement.style.fontSize = localSettings.fontScale === 100 ? "" : `${localSettings.fontScale}%`;
  }, [localSettings]);

  const save = useCallback((next: BrandingSettings) => {
    setLocalSettings(next);
    writeJson(key, next);
  }, [key]);

  const reset = useCallback(() => {
    setLocalSettings(DEFAULTS);
    writeJson(key, DEFAULTS);
  }, [key]);

  const effectiveBranding = companyBranding?.userId === user?.id ? companyBranding : null;
  const settings = useMemo<BrandingSettings>(() => effectiveBranding ? {
    ...localSettings,
    organizationName: effectiveBranding.website_name || DEFAULTS.organizationName,
    tagline: effectiveBranding.website_name ? "by OptiFreight AI" : DEFAULTS.tagline,
    logoDataUrl: effectiveBranding.website_logo_data_url,
  } : localSettings, [effectiveBranding, localSettings]);
  const value = useMemo(() => ({ settings, error, save, reset }), [settings, error, save, reset]);
  return <BrandingContext.Provider value={value}>{children}</BrandingContext.Provider>;
}

export function useBranding(): BrandingValue {
  const value = useContext(BrandingContext);
  if (!value) throw new Error("useBranding must be used inside BrandingProvider");
  return value;
}
