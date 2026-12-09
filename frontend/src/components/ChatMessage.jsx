
import {
  User,
  UserRoundCheck,
  BookOpen,
  PhoneCall,
} from "lucide-react";

import BrandLogo from "./BrandLogo";


export default function ChatMessage({
  message,
  onRequestHuman,
  onRequestCallback,
  // Shown above each answer. The website widget
  // passes the business's own name.
  assistantName = "AI assistant",
  // Named in the note that an answer came from the
  // business's own information.
  businessName,
}) {

  const isUser = message.role === "user";

  // What the assistant proposes. It cannot do these
  // itself: each opens a form the customer reviews.
  const actions = message.actions ?? [];

  const callback = actions.find(
    (action) => action.type === "request_callback"
  );

  const suggestsHuman =
    message.requiresHuman ||
    actions.some(
      (action) => action.type === "create_support_ticket"
    );

  return (

    <div
      className={
        `message-row ${
          isUser ? "user-row" : "assistant-row"
        }`
      }
    >

      <div className="message-avatar">

        {isUser
          ? <User size={18} />
          : <BrandLogo size="avatar" />}

      </div>

      <div className="message-content">

        <span className="message-author">

          {isUser
            ? "You"
            : assistantName}

        </span>

        <div className="message-bubble">

          {message.text}

        </div>

        {!isUser && callback && (

          <div className="escalation-notice">

            <PhoneCall size={17} />

            <span>
              Would you like the team to contact you?
            </span>

            {onRequestCallback && (

              <button
                type="button"
                className="escalation-action"
                onClick={() => onRequestCallback(callback)}
              >
                Review callback request
              </button>

            )}

          </div>

        )}

        {!isUser && !callback && suggestsHuman && (

          <div className="escalation-notice">

            <UserRoundCheck size={17} />

            <span>
              Human assistance recommended.
            </span>

            {onRequestHuman && (

              <button
                type="button"
                className="escalation-action"
                onClick={onRequestHuman}
              >
                Connect me with a person
              </button>

            )}

          </div>

        )}

        {/* Which articles were used is for staff, so
            customers see how many instead of their
            internal codes. */}
        {!isUser &&
          message.sources?.length > 0 && (

          <p className="message-sources">

            <BookOpen size={14} aria-hidden="true" />

            Based on {message.sources.length}{" "}
            {message.sources.length === 1 ? "article" : "articles"}
            {" "}from{" "}
            {businessName
              ? `${businessName}'s`
              : "the business's"}{" "}
            own information.

          </p>

        )}

      </div>

    </div>
  );
}
