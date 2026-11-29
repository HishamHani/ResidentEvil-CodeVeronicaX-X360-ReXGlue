# Android runtime status
- 208/208 generated game units compiled for ARM64 (46210736081).
- SDL/Vulkan units compiled and surface adapter linked (46212984135).
- Android runtime and Xenos shared libraries linked with strict undefined-symbol checking (46216223066).
- Next gate: link all game objects and the real ReXApp host into librecvx.so, export SDL_main, and stage one shared SDL3 library plus runtime and GPU plugin. Android plugin lookup uses the packaged-library namespace; configuration and logs use app-private storage.
- This workflow uses the existing exact XEX solely for local code generation; it does not publish generated code, compiled game libraries or APKs. No Android UI/installer, imported assets, device boot or gameplay claim yet. App-private files/game will be the initial game folder.
