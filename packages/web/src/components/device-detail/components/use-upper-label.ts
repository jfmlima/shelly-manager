import { useTranslation } from "react-i18next";

export function useUpperLabel(section: string): (key: string) => string {
  const { t } = useTranslation();
  return (key) => t(`deviceDetail.components.${section}.${key}`).toUpperCase();
}
