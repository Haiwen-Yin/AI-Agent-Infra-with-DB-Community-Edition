import React from "react";

type Backend = { key: string; zh: string; en: string };

export const productIdentity = JSON.parse(
  document.getElementById("cx-product-identity")?.textContent || "{}",
);

export function DatabaseLabel({ lang }: { lang: "zh" | "en" }) {
  const backend: Backend | undefined = productIdentity.selected_database;
  if (!backend) return null;
  return <span className="cx-deployment-database" data-adapter={backend.key}
    title={lang === "zh" ? "数据库底座" : "Database backend"}>{backend[lang]}</span>;
}
