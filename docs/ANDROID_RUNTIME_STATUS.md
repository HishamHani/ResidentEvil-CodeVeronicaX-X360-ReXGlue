# Android runtime status
- Full guest compilation: 208/208 Android AArch64 objects (run 46210736081).
- SDL/Vulkan source compilation and surface adapter linkage passed (run 46212984135).
- Full runtime build 46214358697 reached the shared-library linker, failing with one reported undefined symbol: rex::filesystem::OpenAndroidContentFileDescriptor.
- Added an Android Storage Access Framework implementation using SDL JNI access, ContentResolver.openFileDescriptor and ParcelFileDescriptor.detachFd. The caller owns the descriptor. URI permission is enforced by Android; no fallback to unrestricted paths.
- Runtime and GPU plugin linkage are being retried with strict undefined-symbol checks intact. JNI calls, file descriptor behavior, fiber switching and GPU presentation are not yet tested on an actual Android device. No playable APK yet.
