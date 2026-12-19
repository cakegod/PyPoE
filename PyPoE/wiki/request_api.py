"""Call the wiki transport method shared by live sessions and injected test transports."""

from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Callable


def send_request(
    api: object, method: str, upload: bytes | None = None, /, **values: str | int
) -> dict[str, object]:
    """Invoke ``_request`` on a live session or an injected transport double.

    Returns:
        The decoded response mapping.

    Raises:
        TypeError: If the API does not provide a callable request method.
    """
    sender = getattr(api, "_request", None)
    if not callable(sender):
        msg = "Wiki API does not provide a request method"
        raise TypeError(msg)
    call = cast("Callable[..., dict[str, object]]", sender)
    if upload is None:
        return call(method, **values)
    return call(method, upload, **values)
