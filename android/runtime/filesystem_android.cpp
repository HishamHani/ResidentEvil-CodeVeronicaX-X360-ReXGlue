// Android Storage Access Framework bridge for the ReXGlue runtime.
// The caller owns the returned descriptor. No filesystem permission bypass.
#include <rex/filesystem.h>
#include <SDL3/SDL_system.h>
#include <jni.h>
#include <cerrno>
#include <string>

namespace rex::filesystem {
void AndroidInitialize() {}
void AndroidShutdown() {}

bool IsAndroidContentUri(std::string_view source) {
    return source.starts_with("content://");
}

int OpenAndroidContentFileDescriptor(std::string_view uri, const char* mode) {
    if (!IsAndroidContentUri(uri) || !mode ||
        uri.find('\0') != std::string_view::npos) {
        errno = EINVAL;
        return -1;
    }
    auto* env = static_cast<JNIEnv*>(SDL_GetAndroidJNIEnv());
    if (!env) {
        errno = ENODEV;
        return -1;
    }
    if (env->PushLocalFrame(24) < 0) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        errno = ENOMEM;
        return -1;
    }
    int fd = -1;
    auto open = [&]() -> int {
        auto activity = static_cast<jobject>(SDL_GetAndroidActivity());
        if (env->ExceptionCheck() || !activity) return -1;
        auto activity_class = env->GetObjectClass(activity);
        if (env->ExceptionCheck() || !activity_class) return -1;
        auto get_resolver = env->GetMethodID(activity_class, "getContentResolver",
            "()Landroid/content/ContentResolver;");
        if (env->ExceptionCheck() || !get_resolver) return -1;
        auto resolver = env->CallObjectMethod(activity, get_resolver);
        if (env->ExceptionCheck() || !resolver) return -1;
        auto uri_class = env->FindClass("android/net/Uri");
        if (env->ExceptionCheck() || !uri_class) return -1;
        auto parse = env->GetStaticMethodID(uri_class, "parse",
            "(Ljava/lang/String;)Landroid/net/Uri;");
        if (env->ExceptionCheck() || !parse) return -1;
        auto uri_string = env->NewStringUTF(std::string(uri).c_str());
        if (env->ExceptionCheck() || !uri_string) return -1;
        auto parsed_uri = env->CallStaticObjectMethod(uri_class, parse, uri_string);
        if (env->ExceptionCheck() || !parsed_uri) return -1;
        auto resolver_class = env->GetObjectClass(resolver);
        if (env->ExceptionCheck() || !resolver_class) return -1;
        auto open_fd = env->GetMethodID(resolver_class, "openFileDescriptor",
            "(Landroid/net/Uri;Ljava/lang/String;)Landroid/os/ParcelFileDescriptor;");
        if (env->ExceptionCheck() || !open_fd) return -1;
        auto mode_string = env->NewStringUTF(mode);
        if (env->ExceptionCheck() || !mode_string) return -1;
        // Resolve detachFd before opening, so no file is left open on lookup failure.
        auto pfd_class = env->FindClass("android/os/ParcelFileDescriptor");
        if (env->ExceptionCheck() || !pfd_class) return -1;
        auto detach = env->GetMethodID(pfd_class, "detachFd", "()I");
        if (env->ExceptionCheck() || !detach) return -1;
        auto close = env->GetMethodID(pfd_class, "close", "()V");
        if (env->ExceptionCheck() || !close) return -1;
        auto pfd = env->CallObjectMethod(resolver, open_fd, parsed_uri, mode_string);
        if (env->ExceptionCheck() || !pfd) return -1;
        jint result = env->CallIntMethod(pfd, detach);
        if (env->ExceptionCheck()) {
            env->ExceptionClear();
            env->CallVoidMethod(pfd, close);
            return -1;
        }
        return result;
    };
    fd = open();
    if (env->ExceptionCheck()) env->ExceptionClear();
    env->PopLocalFrame(nullptr);
    if (fd < 0) errno = EIO;
    return fd;
}
}  // namespace rex::filesystem
