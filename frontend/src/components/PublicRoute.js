import React from "react";
import { Redirect, Route } from "react-router-dom";
import {
  getRole,
  getLoginPath,
  hasPendingOAuthRedirect,
  consumeNextParam,
} from "utils/auth.service";
import { ACCOUNT_TYPE, REDIRECTS } from "utils/consts";

function PublicRoute({ children, ...rest }) {
  const path = rest.path;

  return (
    <Route
      {...rest}
      render={({ location }) => {
        // Route can render on a history update without re-rendering this
        // wrapper. Read the role here so public and private guards agree when
        // Firebase clears the session and redirects to login.
        const role = getRole();
        const redirect = REDIRECTS[role];
        if (
          !redirect ||
          path.includes("/announcement/") ||
          path.includes("/oauth/") ||
          consumeNextParam(location.search) ||
          hasPendingOAuthRedirect()
        ) {
          return children;
        }

        const hubPrefix = role === ACCOUNT_TYPE.HUB ? getLoginPath() || "" : "";
        return <Redirect to={hubPrefix + redirect} />;
      }}
    />
  );
}

export default PublicRoute;
