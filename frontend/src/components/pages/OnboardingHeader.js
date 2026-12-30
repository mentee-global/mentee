import React from "react";
import { css } from "@emotion/css";
import { ArrowLeftOutlined } from "@ant-design/icons";
import { Space } from "antd";
import { Link, useLocation } from "react-router-dom";
import { useTranslation } from "react-i18next";
import LanguageDropdown from "components/LanguageDropdown";
import N50Logo from "resources/N50 Logo_small.png";

export default function OnboardingHeader({ hub }) {
  const { t } = useTranslation();
  const { pathname } = useLocation();

  return (
    <header
      className={css`
        display: grid;
        grid-template-columns: auto minmax(0, 1fr) auto;
        align-items: center;
        gap: 0.75em;
        margin-bottom: 1em;

        @media (max-width: 575px) {
          grid-template-columns: 1fr auto;
        }
      `}
    >
      <Link to="/" id="back">
        <Space>
          <ArrowLeftOutlined />
          {t("common.back")}
        </Space>
      </Link>
      <div
        className={css`
          display: flex;
          align-items: center;
          justify-content: center;
          flex-wrap: wrap;
          gap: 0.5em;
          overflow-wrap: anywhere;
          text-align: center;

          @media (max-width: 575px) {
            grid-column: 1 / -1;
            grid-row: 1;
          }
        `}
      >
        <strong>MENTEE</strong>
        {hub ? (
          <bdi>{hub.name}</bdi>
        ) : pathname.startsWith("/n50/") ? (
          <img src={N50Logo} alt="N50" height="24" />
        ) : null}
      </div>
      <LanguageDropdown size="large" />
    </header>
  );
}
