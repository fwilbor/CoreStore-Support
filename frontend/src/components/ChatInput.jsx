
import {
  Send,
  LoaderCircle,
} from "lucide-react";


export default function ChatInput({
  value,
  onChange,
  onSubmit,
  busy,
  disabled,
}) {

  function handleSubmit(event) {

    event.preventDefault();

    if (busy || disabled || !value.trim()) {
      return;
    }

    onSubmit();
  }

  return (

    <form
      className="chat-form"
      onSubmit={handleSubmit}
    >

      <label
        htmlFor="customer-question"
        className="sr-only"
      >

        Customer question

      </label>

      <div className="input-wrapper">

        <input

          id="customer-question"
          type="text"
          value={value}
          maxLength={2000}

          placeholder="Ask our AI assistant..."

          onChange={(event) =>
            onChange(event.target.value)
          }

          disabled={disabled || busy}
          autoComplete="off"

        />

        <button

          type="submit"
          className="send-button"
          aria-label="Send message"

          disabled={
            busy ||
            disabled ||
            !value.trim()
          }

        >

          {busy

            ? <LoaderCircle
                size={20}
                className="spinner"
              />

            : <Send size={20} />

          }

        </button>

      </div>

      <div className="input-footer">

        <span>
          AI responses may require verification.
        </span>

        <span>
          {value.length}/2000
        </span>

      </div>

    </form>
  );
}

