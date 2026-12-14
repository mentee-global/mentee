import React, { useState, useEffect } from "react";
import { css } from "@emotion/css";
import { Alert, Button, Result, Space, Typography, message } from "antd";
import { Link, withRouter, useParams } from "react-router-dom";
import { ArrowLeftOutlined } from "@ant-design/icons";
import { useTranslation } from "react-i18next";
import LanguageDropdown from "components/LanguageDropdown";
import { ACCOUNT_TYPE, NEW_APPLICATION_STATUS } from "utils/consts";
import MentorProfileForm from "./MentorProfileForm";
import MenteeProfileForm from "./MenteeProfileForm";
import PartnerProfileForm from "components/PartnerProfileForm";
import {
  checkStatusByEmail,
  createAccountProfile,
  getApplicationStatus,
  uploadAccountImage,
} from "utils/api";
import { sendVerificationEmail } from "utils/auth.service";
import useQuery from "utils/hooks/useQuery";

function BuildProfile({ location, history, hub_user }) {
  const { t } = useTranslation();
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [inFirebase, setInFirebase] = useState(false);
  const [isVerified, setIsVerified] = useState(false);
  const [userState, setUserState] = useState("");
  const [applicationData, setApplicationData] = useState(null);
  const [status, setStatus] = useState(hub_user ? "ready" : "loading");
  const [statusRetry, setStatusRetry] = useState(0);

  const query = useQuery();
  // Present only on the hub invite route (/{hubUrl}/invite/:inviteKey); the
  // backend validates it against the hub before accepting the membership.
  const { inviteKey } = useParams();
  var role = location.state?.role || parseInt(query.get("role"));
  if (hub_user) {
    role = ACCOUNT_TYPE.PARTNER;
  }
  const email = location.state?.email || query.get("email");
  var n50_flag = false;
  if (location && location.pathname.includes("n50")) {
    n50_flag = true;
  }

  useEffect(() => {
    if (hub_user && !email) {
      setStatus("ready");
      return;
    }
    if (!role || !email) {
      history.replace("/");
      return;
    }

    let active = true;
    setStatus("loading");
    async function getUserData() {
      try {
        const result = await checkStatusByEmail(email, role);
        if (!active) return;
        if (result.profileExists) {
          history.replace({ pathname: "/login", state: { email, role } });
          return;
        }
        setInFirebase(result.inFirebase);
        setIsVerified(result.isVerified);
        if (!result.inFirebase) {
          const application = await getApplicationStatus(email, role);
          if (!active) return;
          if (!application?.ok && role !== ACCOUNT_TYPE.PARTNER) {
            setStatus("error");
            return;
          }
          setUserState(application?.state);
          setApplicationData(application?.application_data);
        }
        setStatus("ready");
      } catch (_) {
        if (active) setStatus("error");
      }
    }

    getUserData();
    return () => {
      active = false;
    };
  }, [email, history, hub_user, role, statusRetry]);

  const onSubmit = async (profileData) => {
    if (status !== "ready" || loading) return;
    if (!inFirebase && role !== ACCOUNT_TYPE.PARTNER) {
      if (userState !== NEW_APPLICATION_STATUS.BUILDPROFILE && !isVerified) {
        messageApi.error({
          content: t("commonProfile.errorTrainingSteps"),
          duration: 0,
          key: "errorTrainingSteps",
          onClick: () => messageApi.destroy("errorTrainingSteps"),
        });
        return;
      }
    }

    setLoading(true);
    const res = await createAccountProfile(profileData, role, inFirebase);
    const accountId = res?.data?.result?.mentorId;

    if (accountId) {
      var email_new_registered = email ? email : res?.data?.result?.email;
      const verificationRes = await sendVerificationEmail(email_new_registered);
      if (!verificationRes) {
        messageApi.error({
          content: t("verifyEmail.error"),
          duration: 0,
          key: "verifyEmail",
          onClick: () => messageApi.destroy("verifyEmail"),
        });
      }
      if (profileData.changedImage) {
        const uploadImageRes = await uploadAccountImage(
          profileData.image,
          accountId,
          role
        );
        if (!uploadImageRes) {
          messageApi.error({
            content: t("commonProfile.error.uploadImage"),
            duration: 0,
            key: "commonProfile.error.uploadImage",
            onClick: () =>
              messageApi.destroy("commonProfile.error.uploadImage"),
          });
        }
      }
      messageApi.info(t("commonProfile.accountCreated"));
      if (hub_user) {
        history.push({
          pathname: "/" + hub_user.url,
          state: { email: email_new_registered, role },
        });
      } else {
        // Land on the verification interstitial so the user knows to check
        // their inbox before logging in. Verify.js then redirects to the
        // role dashboard once isUserVerified() returns true.
        history.push({
          pathname: n50_flag ? "/n50/verify" : "/verify",
          state: { email: email_new_registered, role },
        });
      }
    } else {
      messageApi.error({
        content: res?.error || t("commonProfile.error.save"),
        duration: 0,
        key: "commonProfile.error.save",
        onClick: () => messageApi.destroy("commonProfile.error.save"),
      });
    }
    setLoading(false);
  };

  const getProfileForm = () => {
    switch (role) {
      case ACCOUNT_TYPE.MENTOR:
        return (
          <MentorProfileForm
            email={email}
            newProfile
            onSubmit={onSubmit}
            applicationData={applicationData}
            loading={loading || status === "loading"}
            n50_flag={n50_flag}
          />
        );
      case ACCOUNT_TYPE.MENTEE:
        return (
          <MenteeProfileForm
            email={email}
            newProfile
            onSubmit={onSubmit}
            applicationData={applicationData}
            loading={loading || status === "loading"}
            n50_flag={n50_flag}
          />
        );
      case ACCOUNT_TYPE.PARTNER:
        return (
          <PartnerProfileForm
            role={ACCOUNT_TYPE.PARTNER}
            email={email}
            newProfile
            onSubmit={onSubmit}
            loading={loading || status === "loading"}
            hub_user={hub_user}
            invite_key={inviteKey}
          />
        );
      default:
        return (
          <Result
            status="error"
            title="Could not get this role's profile form"
          />
        );
    }
  };

  return (
    <div
      className={css`
        width: 100%;
        min-height: 100vh;
        height: 100%;
        overflow: auto;
        display: flex;
        flex-direction: column;
        justify-content: center;
        align-items: center;
      `}
    >
      {contextHolder}
      <div
        className={css`
          width: 70%;
          max-width: 800px;
          background: #fff;
          border-radius: 2em;
          padding: 2em;
          margin: 4em auto;
          box-shadow: 0 1px 4px rgba(5, 145, 255, 0.1);

          @media (max-width: 991px) {
            width: 90%;
            margin: 2em auto;
            padding: 1.5em;
          }

          @media (max-width: 768px) {
            width: 95%;
            padding: 1.5em;
            margin: 1em auto;
          }

          @media (max-width: 575px) {
            width: 100%;
            margin: 0 auto;
            padding: 1em;
            border-radius: 0;
          }
        `}
      >
        <div
          className={css`
            width: 100%;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-direction: row;
            margin-bottom: 1em;

            @media (max-width: 575px) {
              flex-wrap: wrap;
              gap: 0.5em;
            }
          `}
        >
          <Link to={"/"} id="back">
            <Space>
              <ArrowLeftOutlined />
              {t("common.back")}
            </Space>
          </Link>
          <LanguageDropdown size="large" />
        </div>
        <Typography.Title
          level={2}
          style={{ textAlign: "center", width: "100%" }}
          className={css`
            @media (max-width: 575px) {
              font-size: 1.5em !important;
            }
          `}
        >
          {t("apply.buildProfile")}
        </Typography.Title>
        <Typography.Title
          level={3}
          style={{ textAlign: "center", width: "100%" }}
          className={css`
            @media (max-width: 575px) {
              font-size: 1.2em !important;
            }
          `}
        >
          {t("commonProfile.welcome")}
        </Typography.Title>
        {status === "error" && (
          <Alert
            type="warning"
            showIcon
            message={t("apply.errorConnection")}
            action={
              <Button onClick={() => setStatusRetry((n) => n + 1)}>
                {t("common.retry", { defaultValue: "Try again" })}
              </Button>
            }
          />
        )}
        {getProfileForm()}
      </div>
    </div>
  );
}

export default withRouter(BuildProfile);
