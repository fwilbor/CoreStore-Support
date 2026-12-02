
import {
  User,
  UserRoundCheck,
  BookOpen,
} from "lucide-react";

import BrandLogo from "./BrandLogo";


export default function ChatMessage({
  message,
  onRequestHuman,
}) {

  const isUser = message.role === "user";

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
            : "CoreStore AI Assistant"}

        </span>

        <div className="message-bubble">

          {message.text}

        </div>

        {!isUser && message.requiresHuman && (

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

        {!isUser &&
          message.sources?.length > 0 && (

          <details className="message-sources">

            <summary>

              <BookOpen size={14} />

              Knowledge references

            </summary>

            <p>
              {message.sources.join(", ")}
            </p>

          </details>

        )}

      </div>

    </div>
  );
}
