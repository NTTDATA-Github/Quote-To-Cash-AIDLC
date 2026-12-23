import { useCallback, useEffect, useState } from "react";

export type Theme = "light" | "dark";
export type Brand = "teal" | "blue";

const THEME_KEY = "o2c.theme";
const BRAND_KEY = "o2c.brand";

function initialTheme(): Theme {
  const saved = localStorage.getItem(THEME_KEY);
  if (saved === "light" || saved === "dark") return saved;
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function initialBrand(): Brand {
  return localStorage.getItem(BRAND_KEY) === "blue" ? "blue" : "teal";
}

/** Theme and brand, applied to <html> and remembered per browser. */
export function useAppearance() {
  const [theme, setTheme] = useState<Theme>(initialTheme);
  const [brand, setBrand] = useState<Brand>(initialBrand);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem(THEME_KEY, theme);
  }, [theme]);

  useEffect(() => {
    document.documentElement.dataset.brand = brand;
    localStorage.setItem(BRAND_KEY, brand);
  }, [brand]);

  const toggleTheme = useCallback(() => {
    setTheme((t) => (t === "dark" ? "light" : "dark"));
  }, []);
  return { theme, brand, toggleTheme, setBrand };
}
