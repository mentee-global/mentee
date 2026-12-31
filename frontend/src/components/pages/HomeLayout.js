import React, { useEffect, useState } from "react";
import { Col, Row, Space, Tooltip } from "antd";
import { useHistory, withRouter } from "react-router-dom";
import { css } from "@emotion/css";
import LanguageDropdown from "components/LanguageDropdown";
import BugReportModal from "components/BugReportModal";
import BigLogoImage from "resources/Mentee_logo_letter.png";
import N50Logo from "resources/N50_logo.png";
import { useMediaQuery } from "react-responsive";
import { FormOutlined } from "@ant-design/icons";
import { useTranslation } from "react-i18next";

function HomeLayout({ children, ignoreHomeLayout, allHubData, location }) {
  const { t } = useTranslation();
  const isTablet = useMediaQuery({ query: `(max-width: 991px)` });
  const history = useHistory();
  const [checkFlagInviteLink, setCheckFlagInviteLink] = useState(false);
  const [isBugReportOpen, setIsBugReportOpen] = useState(false);

  // allHubData is keyed without a trailing slash ("/YidanPrize"), but React
  // Router matches "/YidanPrize/" too, so location.pathname can carry a trailing
  // slash. Strip it before looking up the hub, otherwise the lookup misses and
  // the hub logo silently falls back to the bare gradient panel.
  const hubKey = location.pathname.replace(/\/+$/, "") || "/";

  useEffect(() => {
    setCheckFlagInviteLink(false);
    // The invite key no longer ships in allHubData; invite pages are now any
    // path under a known hub's "/invite/" segment.
    Object.keys(allHubData).map((hub_url) => {
      if (location.pathname.startsWith(hub_url + "/invite/")) {
        setCheckFlagInviteLink(true);
      }
      return true;
    });
  }, [location, allHubData]);

  const ignoreLayoutPaths = [
    "/application-form",
    "/application-training",
    "/build-profile",
    "/digital-sign",
    "/verify",
    "/n50/application-form",
    "/n50/application-training",
    "/n50/build-profile",
    "/n50/verify",
  ];

  const N50Path = [
    "/n50",
    "/n50/login",
    "/n50/mentor/login",
    "/n50/mentee/login",
    "/n50/partner/login",
    "/n50/apply",
    "/n50/application-form",
    "/n50/application-training",
    "/n50/build-profile",
  ];

  const homeLayoutPaths = [
    "/",
    "/login",
    "/mentor/login",
    "/mentee/login",
    "/partner/login",
    "/readonly/login",
    "/admin",
    "/support",
    "/apply",
    "/application-form",
    "/application-training",
    "/build-profile",
    "/forgot-password",
  ];

  if (
    ignoreHomeLayout ||
    ignoreLayoutPaths.includes(location.pathname) ||
    location.pathname.replace(/\/+$/, "").endsWith("/verify") ||
    checkFlagInviteLink ||
    location.pathname.includes("/announcement/") ||
    location.pathname.startsWith("/oauth/")
  ) {
    return children;
  }

  return (
    <Row
      className={css`
        height: 100vh;
        width: 100vw;
      `}
    >
      <Col
        span={isTablet ? 24 : 11}
        className={css`
          @media (max-width: 991px) and (min-width: 319px) {
            display: flex;
            justify-content: center;
          }
          @media (max-width: 991px) {
            background: linear-gradient(
              126deg,
              rgba(247, 121, 125, 0.3),
              rgba(251, 216, 134, 0.3),
              rgba(246, 79, 89, 0.3)
            );
            background-size: 400% 400%;
            -webkit-animation: Gradient 7s ease infinite;
            animation: Gradient 7s ease infinite;

            @keyframes Gradient {
              0% {
                background-position: 0% 50%;
              }
              50% {
                background-position: 100% 50%;
              }
              100% {
                background-position: 0% 50%;
              }
            }
          }
        `}
      >
        {isTablet && N50Path.includes(location.pathname) ? (
          <>
            <img
              src={N50Logo}
              alt={""}
              className={css`
                position: absolute;
                top: 0em;
                height: 120px;
              `}
            />
            <div style={{ position: "absolute", bottom: "10px" }}>
              <div
                style={{
                  display: "flex",
                  justifyContent: "end",
                  paddingRight: "10px",
                }}
              >
                <div
                  style={{
                    fontSize: "16px",
                    fontStyle: "italic",
                    paddingTop: "15px",
                  }}
                >
                  {t("common.powered_by")}
                </div>
                <div>
                  <img
                    src={BigLogoImage}
                    alt={""}
                    className={css`
                      width: 40px;
                      cursor: pointer;
                      margin-left: 10px;
                    `}
                    onClick={() => history.push("/")}
                  />
                </div>
              </div>
            </div>
          </>
        ) : (
          <img
            src={BigLogoImage}
            alt={""}
            className={css`
              position: absolute;
              top: 1em;
              left: 0.5em;
              height: 50px;
              cursor: pointer;
            `}
            onClick={() => history.push("/")}
          />
        )}
        <Space
          className={css`
            position: absolute;
            top: 1em;
            right: 1em;
            cursor: pointer;
          `}
          size="middle"
        >
          <Tooltip title={t("common.bug")}>
            <FormOutlined
              className={css`
                font-size: large;
              `}
              onClick={() => setIsBugReportOpen(true)}
            />
          </Tooltip>
          <LanguageDropdown size="large" />
        </Space>

        <div
          className={css`
            display: flex;
            flex-direction: column;
            justify-content: center;
            height: 100%;
            padding: 4em;
            @media (max-width: 991px) {
              padding: 2em;
              padding-top: 6em;
              justify-content: flex-start;
              align-self: center;
              min-width: 500px;
            }

            @media (max-width: 575px) {
              width: 100%;
              min-width: 0px;
            }
          `}
        >
          {children}
        </div>
      </Col>
      {!isTablet && (
        <Col
          span={13}
          className={css`
            padding: 1.5em;
          `}
        >
          <div
            className={css`
              padding-left: 0em;
              border-radius: 2em;
              position: relative;
              text-align: center;
              width: 100%;
              height: 100%;
              background: #c6ffdd;
              background: linear-gradient(126deg, #f7797d, #fbd786, #f64f59);
              background-size: 400% 400%;
              -webkit-animation: Gradient 15s ease infinite;
              animation: Gradient 15s ease infinite;

              @keyframes Gradient {
                0% {
                  background-position: 0% 50%;
                }
                50% {
                  background-position: 100% 50%;
                }
                100% {
                  background-position: 0% 50%;
                }
              }
            `}
          >
            {allHubData && allHubData[hubKey] ? (
              <>
                <div
                  style={{
                    position: "relative",
                    width: "100%",
                    height: "100%",
                    textAlign: "center",
                    verticalAlign: "middle",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                  }}
                >
                  <img
                    alt=""
                    src={allHubData[hubKey].image?.url || BigLogoImage}
                    style={
                      allHubData[hubKey].image?.url
                        ? { maxWidth: "100%" }
                        : { width: "100%", maxWidth: "200px", fillOpacity: 0.7 }
                    }
                  />
                  <div
                    style={{
                      width: "100%",
                      textAlign: "right",
                      marginBottom: "0px",
                      position: "absolute",
                      bottom: "10px",
                      paddingRight: "20px",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "end" }}>
                      <div
                        style={{
                          fontSize: "20px",
                          fontStyle: "italic",
                          paddingTop: "15px",
                        }}
                      >
                        {t("common.powered_by")}
                      </div>
                      <div>
                        <img
                          src={BigLogoImage}
                          alt={""}
                          className={css`
                            width: 50px;
                            cursor: pointer;
                            margin-left: 10px;
                          `}
                          onClick={() => history.push("/")}
                        />
                      </div>
                    </div>
                  </div>
                </div>
              </>
            ) : (
              <>
                {homeLayoutPaths.includes(location.pathname) && (
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "center",
                      paddingTop: "35%",
                    }}
                  >
                    <img
                      src={BigLogoImage}
                      alt={""}
                      className={css`
                        width: 100%;
                        max-width: 200px;
                        fill-opacity: 0.7;
                      `}
                    />
                  </div>
                )}
                {N50Path.includes(location.pathname) && (
                  <>
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "center",
                        paddingTop: "30%",
                      }}
                    >
                      <img
                        src={N50Logo}
                        alt={""}
                        className={css`
                          width: 100%;
                          max-width: 300px;
                          fill-opacity: 0.7;
                        `}
                      />
                    </div>
                    <div
                      style={{
                        width: "100%",
                        textAlign: "right",
                        marginBottom: "0px",
                        position: "absolute",
                        bottom: "10px",
                        right: "20px",
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "end" }}>
                        <div
                          style={{
                            fontSize: "20px",
                            fontStyle: "italic",
                            paddingTop: "15px",
                          }}
                        >
                          {t("common.powered_by")}
                        </div>
                        <div>
                          <img
                            src={BigLogoImage}
                            alt={""}
                            className={css`
                              width: 50px;
                              cursor: pointer;
                              margin-left: 10px;
                            `}
                            onClick={() => history.push("/")}
                          />
                        </div>
                      </div>
                    </div>
                  </>
                )}
              </>
            )}
          </div>
        </Col>
      )}
      <BugReportModal
        open={isBugReportOpen}
        onClose={() => setIsBugReportOpen(false)}
        contextLabel="home-layout"
      />
    </Row>
  );
}

export default withRouter(HomeLayout);
