"""What a script can ask of the camera and of the eyes, with a tag such as `[close]`."""

CAMERA, SCREEN, CLOSE, WIDE = "camera", "screen", "close", "wide"
# Tag -> what it does. Each holds until the next tag, and leaves the mood as it was.
DIRECTIONS = {
    CAMERA: "Looks straight into the camera",
    SCREEN: "Looks at the screen straight ahead",
    CLOSE: "The camera cuts to the face",
    WIDE: "The camera cuts to a wider picture",
}
