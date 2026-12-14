import React, { useEffect, useState, useRef } from "react";
import { withRouter } from "react-router-dom";
import { useSelector, useDispatch } from "react-redux";

import MessagesSidebar from "components/MessagesSidebar";
import { Alert, Button, Layout } from "antd";
import { useTranslation } from "react-i18next";
import MessagesChatArea from "components/MessagesChatArea";
import {
  getLatestMessages,
  getMessageData,
  getDirectMessagesPage,
  fetchPartners,
} from "utils/api";
import socket from "utils/socket";
import { getProfileId } from "utils/auth.service";

import "../css/Messages.scss";
import { setActiveMessageId } from "features/messagesSlice";
import { updateNotificationsCount } from "features/notificationsSlice";

// How many messages to load per page when scrolling up through a thread.
const THREAD_PAGE_SIZE = 30;
const asArray = (value) => (Array.isArray(value) ? value : []);
const objectId = (value) => value?.$oid || value;

function Messages(props) {
  const { history } = props;
  const { t } = useTranslation();
  const dispatch = useDispatch();
  const [latestConvos, setLatestConvos] = useState([]);
  const [paused, setPaused] = useState(false);
  const activeMessageId = useSelector(
    (state) => state.messages.activeMessageId
  );
  const [messages, setMessages] = useState([]);
  const [loadedThread, setLoadedThread] = useState(null);
  const [threadError, setThreadError] = useState(false);
  const [threadRetry, setThreadRetry] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [beforeCursor, setBeforeCursor] = useState(null);
  // Always-current activeMessageId so async fetches can detect a conversation
  // switch and avoid writing one thread's messages into another.
  const activeMessageIdRef = useRef(activeMessageId);
  activeMessageIdRef.current = activeMessageId;
  const [loading, setLoading] = useState(false);
  const [isBookingVisible, setBookingVisible] = useState(false);
  const [inviteeId, setinviteeId] = useState();
  const [restrictedPartners, setRestrictedPartners] = useState([]);
  // Fall back to the stored profile id so the sidebar can load on a hard
  // reload before redux finishes hydrating the user (otherwise getLatestMessages
  // short-circuits on an undefined id and the conversation list shows empty).
  const reduxProfileId = useSelector((state) => state.user.user?._id?.$oid);
  const profileId = reduxProfileId || getProfileId();
  const user = useSelector((state) => state.user.user);
  const [sidebarLoading, setSidebarLoading] = useState(false);

  const messageListener = (data) => {
    async function fetchLatest() {
      setSidebarLoading(true);
      const result = await getLatestMessages(profileId);
      if (!result?.error) setLatestConvos(asArray(result?.data));
      setSidebarLoading(false);
    }
    fetchLatest();
    if (data?.allowBooking === "true") {
      setBookingVisible(true);
      setinviteeId(data.inviteeId);
    }
    const senderId = objectId(data?.sender_id);
    if (senderId === activeMessageId) {
      setPaused(data.paused_flag);
      setMessages((prevMessages) => [...prevMessages, data]);
      dispatch(
        updateNotificationsCount({
          recipient: profileId,
          sender: senderId,
        })
      );
    }
  };

  useEffect(() => {
    if (socket && profileId) {
      socket.on(profileId, messageListener);
      return () => {
        socket.off(profileId, messageListener);
      };
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [socket, profileId, activeMessageId]);

  useEffect(() => {
    async function getData() {
      setSidebarLoading(true);
      const data = await getLatestMessages(profileId);
      const restricted_partners = await fetchPartners(true, null);
      setRestrictedPartners(asArray(restricted_partners).filter(Boolean));
      if (data?.error) {
        setSidebarLoading(false);
        return;
      }
      const latest = asArray(data?.data);
      setLatestConvos(latest);
      // Only auto-open the first contact when the URL doesn't already point at a
      // specific conversation. Otherwise a refresh (or deep-link) on one thread
      // would bounce the user to the first contact instead of staying put.
      const currentReceiver = props.match?.params?.receiverId;
      const hasValidReceiver = currentReceiver && currentReceiver.length > 3;
      if (latest.length) {
        let unread_message_senders = [];
        latest.forEach((message_item) => {
          if (
            message_item.message_read === false &&
            !unread_message_senders.includes(message_item.otherId)
          ) {
            unread_message_senders.push(message_item.otherId);
            dispatch(
              updateNotificationsCount({
                recipient: profileId,
                sender: message_item.otherId,
              })
            );
          }
        });

        if (
          window.location.pathname.includes("/messages/") &&
          !hasValidReceiver
        ) {
          history.push(
            `/messages/${latest[0].otherId}?user_type=${
              latest[0].otherUser?.user_type ?? ""
            }`
          );
        }
      } else {
        if (window.location.pathname.includes("/messages/")) {
          history.push("/messages/3");
        }
      }
      setSidebarLoading(false);
    }

    if (profileId) {
      getData();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [profileId]);

  const receiverId = props.match?.params?.receiverId ?? null;
  const query = new URLSearchParams(props.location.search);
  const userType = query.get("user_type");
  const deepLinkMessageId = query.get("message_id");
  const threadKey = `${profileId}:${receiverId}`;
  const isLoadedThread = loadedThread === threadKey;

  useEffect(() => {
    dispatch(setActiveMessageId(receiverId));
  }, [dispatch, receiverId]);

  useEffect(() => {
    setThreadError(false);
    if (!profileId || !receiverId || receiverId.length <= 3) {
      setLoading(false);
      return;
    }

    let active = true;
    setLoading(true);
    async function getData() {
      try {
        if (deepLinkMessageId) {
          const full = await getMessageData(profileId, receiverId);
          if (!active) return;
          setMessages(asArray(full));
          setHasMore(false);
          setBeforeCursor(null);
        } else {
          const {
            messages: page,
            error,
            hasMore,
            nextBefore,
            nextBeforeId,
          } = await getDirectMessagesPage(profileId, receiverId, {
            limit: THREAD_PAGE_SIZE,
          });
          if (!active) return;
          if (error) {
            setThreadError(true);
            return;
          }
          setMessages(asArray(page));
          setHasMore(hasMore);
          setBeforeCursor(
            nextBefore && nextBeforeId
              ? { before: nextBefore, beforeId: nextBeforeId }
              : null
          );
        }
        setLoadedThread(threadKey);
      } catch (error) {
        if (!active) return;
        console.error(error);
        setThreadError(true);
      } finally {
        if (active) setLoading(false);
      }
    }
    getData();
    return () => {
      active = false;
    };
  }, [profileId, receiverId, deepLinkMessageId, threadKey, threadRetry]);

  const refreshLatestConvos = (delay = 500) => {
    setTimeout(async () => {
      const result = await getLatestMessages(profileId);
      if (!result?.error) setLatestConvos(asArray(result?.data));
    }, delay);
  };

  const addMyMessage = (msg) => {
    setMessages((prevMessages) => [...prevMessages, msg]);
    refreshLatestConvos();
  };

  // Reconcile an optimistically-rendered message once the server acks: patch it
  // in place (e.g. mark it delivered or held) matched by its client temp id.
  const updateMyMessage = (tempId, patch) => {
    setMessages((prev) =>
      prev.map((m) => (m._tempId === tempId ? { ...m, ...patch } : m))
    );
    // Once a message is actually delivered, refresh the sidebar previews (the
    // server now has it). Held messages never enter the delivered list.
    if (patch && patch.pending === false && !patch.held) {
      refreshLatestConvos(700);
    }
  };

  // Drop an optimistic message that failed to send.
  const removeMyMessage = (tempId) => {
    setMessages((prev) => prev.filter((m) => m._tempId !== tempId));
  };

  // Fetch the next older page when the user scrolls to the top of a thread and
  // prepend it. The keyset cursor is exclusive so pages don't overlap; the _id
  // de-dupe is just defense-in-depth.
  const loadOlderMessages = async () => {
    if (!isLoadedThread || !hasMore || loadingOlder || !beforeCursor) return;
    const convo = activeMessageId;
    setLoadingOlder(true);
    try {
      const result = await getDirectMessagesPage(profileId, activeMessageId, {
        limit: THREAD_PAGE_SIZE,
        before: beforeCursor.before,
        beforeId: beforeCursor.beforeId,
      });
      // Drop the result if the user switched conversations mid-fetch.
      if (activeMessageIdRef.current !== convo) return;
      // On a transient failure, leave the cursor and hasMore intact so the user
      // can retry by scrolling up again, rather than permanently stranding
      // older history behind a false "end of history".
      if (result.error) return;
      const {
        messages: older,
        hasMore: more,
        nextBefore,
        nextBeforeId,
      } = result;
      setMessages((prev) => {
        const existingIds = new Set(
          prev.map((m) => m?._id?.$oid).filter(Boolean)
        );
        const deduped = asArray(older).filter(
          (m) => !existingIds.has(m?._id?.$oid)
        );
        if (deduped.length === 0) return prev;
        return [...deduped, ...prev];
      });
      setHasMore(more);
      setBeforeCursor(
        nextBefore && nextBeforeId
          ? { before: nextBefore, beforeId: nextBeforeId }
          : null
      );
    } finally {
      setLoadingOlder(false);
    }
  };

  // BUG: If we swap between breakpoints of mobile/desktop, the sidebar will not update
  // This is because the sidebar is not a child of the layout, so it does not get re-rendered
  // when the layout changes
  return (
    <Layout className="messages-container" style={{ backgroundColor: "white" }}>
      <MessagesSidebar
        latestConvos={latestConvos}
        activeMessageId={activeMessageId}
        restrictedPartners={restrictedPartners}
        user={user}
        loading={sidebarLoading}
      />
      <Layout style={{ backgroundColor: "white" }}>
        {threadError && (
          <Alert
            type="warning"
            showIcon
            message={t("apply.errorConnection")}
            action={
              <Button onClick={() => setThreadRetry((count) => count + 1)}>
                {t("common.retry", { defaultValue: "Try again" })}
              </Button>
            }
          />
        )}
        <MessagesChatArea
          messages={isLoadedThread ? messages : []}
          activeMessageId={activeMessageId}
          socket={socket}
          addMyMessage={addMyMessage}
          updateMyMessage={updateMyMessage}
          removeMyMessage={removeMyMessage}
          otherId={activeMessageId}
          userType={userType}
          loading={loading}
          isBookingVisible={isBookingVisible}
          inviteeId={inviteeId}
          restrictedPartners={restrictedPartners}
          user={user}
          paused={paused}
          hasMore={isLoadedThread && hasMore}
          loadingOlder={loadingOlder}
          loadOlderMessages={loadOlderMessages}
        />
      </Layout>
    </Layout>
  );
}

export default withRouter(Messages);
