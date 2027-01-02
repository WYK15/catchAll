#include <android/log.h>
#include <dlfcn.h>
#include <elf.h>
#include <jni.h>
#include <link.h>
#include <sys/mman.h>
#include <unistd.h>

#include <atomic>
#include <cerrno>
#include <cstdint>
#include <cstring>
#include <mutex>
#include <string>
#include <vector>

namespace {

constexpr const char *kTag = "CatchFlutter";

#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, kTag, __VA_ARGS__)
#define LOGW(...) __android_log_print(ANDROID_LOG_WARN, kTag, __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, kTag, __VA_ARGS__)

struct PatternByte {
    uint8_t value;
    uint8_t mask;
};

struct PatternSpec {
    const char *name;
    const char *pattern;
    int retval;
};

#if defined(__aarch64__)
constexpr const char *kArchName = "arm64";
constexpr size_t kScanStep = 4;
constexpr PatternSpec kPatterns[] = {
    {
        "arm64_ssl_verify_peer_cert_1",
        "F? 0F 1C F8 F? 5? 01 A9 F? 5? 02 A9 F? ?? 03 A9 ?? ?? ?? ?? 68 1A 40 F9",
        0,
    },
    {
        "arm64_ssl_verify_peer_cert_2",
        "F? 43 01 D1 FE 67 01 A9 F8 5F 02 A9 F6 57 03 A9 F4 4F 04 A9 13 00 40 F9 F4 03 00 AA 68 1A 40 F9",
        0,
    },
    {
        "arm64_ssl_verify_peer_cert_3",
        "FF 43 01 D1 FE 67 01 A9 ?? ?? 06 94 ?? 7? 06 94 68 1A 40 F9 15 15 41 F9 B5 00 00 B4 B6 4A 40 F9",
        0,
    },
    {
        "arm64_ssl_crypto_x509_session_verify_cert_chain",
        "FF ?3 01 D1 F? ?? 01 A9 ?? ?? ?? 94 ?? ?? ?? 52 48 00 00 39 1A 50 40 F9 DA 02 00 B4 48 03 40 F9",
        1,
    },
};
#elif defined(__arm__)
constexpr const char *kArchName = "arm";
constexpr size_t kScanStep = 2;
constexpr PatternSpec kPatterns[] = {
    {
        "arm_ssl_verify_peer_cert_thumb",
        "2D E9 F? 4? D0 F8 00 80 81 46 D8 F8 18 00 D0 F8",
        0,
    },
};
#elif defined(__x86_64__)
constexpr const char *kArchName = "x86_64";
constexpr size_t kScanStep = 1;
constexpr PatternSpec kPatterns[] = {
    {
        "x64_ssl_verify_peer_cert_1",
        "55 41 57 41 56 41 55 41 54 53 50 49 89 F? 4? 8B ?? 4? 8B 4? 30 4C 8B ?? ?? 0? 00 00 4D 85 ?? 74 1? 4D 8B",
        0,
    },
    {
        "x64_ssl_verify_peer_cert_2",
        "55 41 57 41 56 41 55 41 54 53 48 83 EC 18 49 89 FF 48 8B 1F 48 8B 43 30 4C 8B A0 28 02 00 00 4D 85 E4 74",
        0,
    },
    {
        "x64_ssl_verify_peer_cert_3",
        "55 41 57 41 56 41 55 41 54 53 48 83 EC 18 49 89 FE 4C 8B 27 49 8B 44 24 30 48 8B 98 D0 01 00 00 48 85 DB",
        0,
    },
};
#elif defined(__i386__)
constexpr const char *kArchName = "x86";
constexpr size_t kScanStep = 1;
constexpr PatternSpec kPatterns[] = {
    {
        "x86_ssl_verify_peer_cert_1",
        "55 89 E5 53 57 56 83 E4 F0 83 EC 20 E8 00 00 00 00 5B 81 C3 2B 79 66 00 8B 7D 08 8B 17 8B 42 18 8B 80 88 01",
        0,
    },
};
#else
constexpr const char *kArchName = "unsupported";
constexpr size_t kScanStep = 1;
constexpr PatternSpec kPatterns[] = {};
#endif

int hex_nibble(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

std::vector<PatternByte> parse_pattern(const char *str) {
    std::vector<PatternByte> out;
    const char *p = str;
    while (*p != '\0') {
        while (*p == ' ' || *p == '\t') ++p;
        if (*p == '\0' || *(p + 1) == '\0') break;
        char hi = *p++;
        char lo = *p++;
        uint8_t val = 0;
        uint8_t mask = 0;
        if (hi != '?') {
            int n = hex_nibble(hi);
            if (n >= 0) {
                val |= static_cast<uint8_t>(n << 4);
                mask |= 0xF0;
            }
        }
        if (lo != '?') {
            int n = hex_nibble(lo);
            if (n >= 0) {
                val |= static_cast<uint8_t>(n);
                mask |= 0x0F;
            }
        }
        out.push_back(PatternByte{val, mask});
    }
    return out;
}

uintptr_t scan_range(uintptr_t start, size_t size, const std::vector<PatternByte> &pat) {
    if (pat.empty() || size < pat.size()) {
        return 0;
    }
    const auto *base = reinterpret_cast<const uint8_t *>(start);
    const size_t limit = size - pat.size();
    const uint8_t first_val = pat[0].value;
    const uint8_t first_mask = pat[0].mask;

    for (size_t i = 0; i <= limit; i += kScanStep) {
        if ((base[i] & first_mask) != first_val) {
            continue;
        }
        bool matched = true;
        for (size_t j = 1; j < pat.size(); ++j) {
            if ((base[i + j] & pat[j].mask) != pat[j].value) {
                matched = false;
                break;
            }
        }
        if (matched) {
            return start + i;
        }
    }
    return 0;
}

bool patch_return_constant(uintptr_t addr, int retval) {
    uint8_t patch[8];
    size_t patch_len = 0;

#if defined(__aarch64__)
    // mov w0, #0 / #1 ; ret
    const uint32_t insns[2] = {
        retval ? 0x52800020u : 0x52800000u,
        0xD65F03C0u,
    };
    std::memcpy(patch, insns, sizeof(insns));
    patch_len = sizeof(insns);
#elif defined(__arm__)
    // Clear Thumb bit if passed from dlsym; Thumb-2 pattern is at even address.
    bool is_thumb = (addr & 1u) != 0 || true;
    addr &= ~static_cast<uintptr_t>(1u);
    if (is_thumb) {
        // movs r0, #0 / #1 ; bx lr (Thumb-2)
        const uint16_t insns[2] = {
            static_cast<uint16_t>(retval ? 0x2001u : 0x2000u),
            0x4770u,
        };
        std::memcpy(patch, insns, sizeof(insns));
        patch_len = sizeof(insns);
    } else {
        const uint32_t insns[2] = {
            retval ? 0xE3A00001u : 0xE3A00000u,
            0xE12FFF1Eu,
        };
        std::memcpy(patch, insns, sizeof(insns));
        patch_len = sizeof(insns);
    }
#elif defined(__x86_64__) || defined(__i386__)
    if (retval == 0) {
        // xor eax, eax ; ret
        const uint8_t insns[] = {0x31, 0xC0, 0xC3};
        std::memcpy(patch, insns, sizeof(insns));
        patch_len = sizeof(insns);
    } else {
        // mov eax, 1 ; ret
        const uint8_t insns[] = {0xB8, 0x01, 0x00, 0x00, 0x00, 0xC3};
        std::memcpy(patch, insns, sizeof(insns));
        patch_len = sizeof(insns);
    }
#else
    (void)addr;
    (void)retval;
    return false;
#endif

    const long page_size_raw = sysconf(_SC_PAGESIZE);
    const size_t page_size = page_size_raw > 0 ? static_cast<size_t>(page_size_raw) : 4096u;
    const uintptr_t page_start = addr & ~(static_cast<uintptr_t>(page_size) - 1u);
    const uintptr_t page_end = (addr + patch_len + page_size - 1u) & ~(static_cast<uintptr_t>(page_size) - 1u);
    const size_t protect_len = static_cast<size_t>(page_end - page_start);

    void *prot_addr = reinterpret_cast<void *>(page_start);
    if (mprotect(prot_addr, protect_len, PROT_READ | PROT_WRITE | PROT_EXEC) != 0) {
        if (mprotect(prot_addr, protect_len, PROT_READ | PROT_WRITE) != 0) {
            LOGE("mprotect(RW) failed at 0x%lx: errno=%d",
                 static_cast<unsigned long>(addr), errno);
            return false;
        }
    }

    std::memcpy(reinterpret_cast<void *>(addr), patch, patch_len);
    __builtin___clear_cache(
        reinterpret_cast<char *>(addr),
        reinterpret_cast<char *>(addr + patch_len));

    if (mprotect(prot_addr, protect_len, PROT_READ | PROT_EXEC) != 0) {
        LOGW("mprotect(RX) restore failed at 0x%lx: errno=%d",
             static_cast<unsigned long>(addr), errno);
    }
    return true;
}

struct ExecRange {
    uintptr_t start;
    size_t size;
};

struct FlutterModuleInfo {
    bool found = false;
    std::string name;
    uintptr_t base = 0;
    std::vector<ExecRange> exec_ranges;
};

int find_flutter_cb(struct dl_phdr_info *info, size_t /*size*/, void *data) {
    if (!info || !info->dlpi_name || info->dlpi_name[0] == '\0') {
        return 0;
    }
    if (std::strstr(info->dlpi_name, "libflutter.so") == nullptr) {
        return 0;
    }
    auto *out = static_cast<FlutterModuleInfo *>(data);
    out->found = true;
    out->name = info->dlpi_name;
    out->base = static_cast<uintptr_t>(info->dlpi_addr);
    for (ElfW(Half) i = 0; i < info->dlpi_phnum; ++i) {
        const ElfW(Phdr) &ph = info->dlpi_phdr[i];
        if (ph.p_type == PT_LOAD && (ph.p_flags & PF_X) != 0 && ph.p_memsz > 0) {
            out->exec_ranges.push_back(ExecRange{
                static_cast<uintptr_t>(info->dlpi_addr + ph.p_vaddr),
                static_cast<size_t>(ph.p_memsz),
            });
        }
    }
    return 1;
}

std::mutex g_mutex;
std::atomic<bool> g_patched{false};

int patch_flutter_impl() {
    if (g_patched.load(std::memory_order_acquire)) {
        return 1;
    }
    std::lock_guard<std::mutex> lock(g_mutex);
    if (g_patched.load(std::memory_order_relaxed)) {
        return 1;
    }

    FlutterModuleInfo mod;
    dl_iterate_phdr(find_flutter_cb, &mod);
    if (!mod.found) {
        return 0;
    }

    LOGI("Found %s (arch=%s, base=0x%lx, exec_segments=%zu)",
         mod.name.c_str(), kArchName,
         static_cast<unsigned long>(mod.base),
         mod.exec_ranges.size());

    // 1. Fast path for debug/profile builds with exported BoringSSL symbols.
    void *handle = dlopen(mod.name.c_str(), RTLD_NOLOAD);
    if (handle != nullptr) {
        if (void *sym = dlsym(handle, "ssl_verify_peer_cert")) {
            auto addr = reinterpret_cast<uintptr_t>(sym);
            if (patch_return_constant(addr, 0)) {
                LOGI("Patched exported symbol ssl_verify_peer_cert at +0x%lx (retval=0)",
                     static_cast<unsigned long>(addr - mod.base));
                g_patched.store(true, std::memory_order_release);
                dlclose(handle);
                return 2;
            }
        }
        if (void *sym = dlsym(handle, "ssl_crypto_x509_session_verify_cert_chain")) {
            auto addr = reinterpret_cast<uintptr_t>(sym);
            if (patch_return_constant(addr, 1)) {
                LOGI("Patched exported symbol ssl_crypto_x509_session_verify_cert_chain at +0x%lx (retval=1)",
                     static_cast<unsigned long>(addr - mod.base));
                g_patched.store(true, std::memory_order_release);
                dlclose(handle);
                return 2;
            }
        }
        dlclose(handle);
    }

    // 2. Pattern scan across executable PT_LOAD segments of libflutter.so.
    for (const auto &spec : kPatterns) {
        const auto parsed = parse_pattern(spec.pattern);
        for (const auto &seg : mod.exec_ranges) {
            const uintptr_t match = scan_range(seg.start, seg.size, parsed);
            if (match != 0) {
                if (patch_return_constant(match, spec.retval)) {
                    LOGI("Matched %s at +0x%lx (retval=%d)",
                         spec.name,
                         static_cast<unsigned long>(match - mod.base),
                         spec.retval);
                    g_patched.store(true, std::memory_order_release);
                    return 2;
                }
                LOGE("Matched %s at +0x%lx but patch_return_constant failed",
                     spec.name,
                     static_cast<unsigned long>(match - mod.base));
                return -1;
            }
        }
    }

    LOGW("No Flutter TLS pattern matched in %s (arch=%s)", mod.name.c_str(), kArchName);
    return -1;
}

}  // namespace

extern "C" JNIEXPORT jint JNICALL
Java_com_catchall_catchflutter_NativeBridge_nativePatchFlutter(JNIEnv * /*env*/, jclass /*clazz*/) {
    return static_cast<jint>(patch_flutter_impl());
}
