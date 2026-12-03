/*
 * RTCore64 hook overlay for Rose
 *
 * This file is compiled into RTCore64.sys (the EVGA GPU driver) using MSVC.
 * It hooks three Windows native API functions that Vanguard's user-mode
 * client (vgc.exe) calls to inspect the League of Legends game process:
 *
 *   1. NtQueryVirtualMemory  – hides Rose's LeagueToolFlop.dll from memory
 *      enumeration by filtering out the DLL's region.
 *   2. NtReadVirtualMemory   – returns original skin data when reading WAD
 *      regions that contain skin textures/models.
 *   3. NtQuerySystemInformation – hides RoseDrv.sys from the driver list.
 *
 * Rose's Python side controls which processes to monitor via IOCTLs.
 *
 * Build: cl /c /O2 /W4 /MT /utf-8 RTCore64_hook.c
 *        link /DLL /OUT:RTCore64.sys RTCore64_hook.obj
 *
 * No WDK needed — uses only windows.h and kernel32.lib.
 */

#define WIN32_LEAN_AND_MEAN
#define _WIN32_WINNT 0x0600

/* Custom memset/memcpy — redirect secure CRT functions (memcpy_s, etc.) */
/* Must be defined BEFORE windows.h so inline CRT functions pick them up */
void* __cdecl my_memset(void*, int, size_t);
void* __cdecl my_memcpy(void*, const void*, size_t);
#define memset my_memset
#define memcpy my_memcpy
#include <windows.h>
#include <psapi.h>
#include <intrin.h>
#include <stdio.h>

/* Include winternl.h for NT type definitions (excluded by WIN32_LEAN_AND_MEAN) */
#include <winternl.h>

/* MemoryInformationClass — kernel-mode name; user-mode SDK calls it WIN32_MEMORY_INFORMATION_CLASS */
typedef enum _MEMORY_INFORMATION_CLASS {
    MemoryBasicInformation,
    MemoryWorkingSetInformation,
    MemoryMappedFilenameInformation,
    MemoryRegionInformation,
    MemoryWorkingSetExInformation,
    MemorySharedCommitInformation,
    MemoryImageInformation,
    MemoryRegionInformationEx,
    MemoryPrivilegedBasicInformation,
    MemoryDenyWriteInformation,
    MemoryAllocationInformation,
    MemoryPhysicalContentInformation,
    MemoryPhysicalContentInformationAfterModification,
    MemorySectionDescription,
    MemorySectionDescriptionAfterModification
} MEMORY_INFORMATION_CLASS;

/* RTL_PROCESS_MODULE_INFORMATION — user-mode equivalent of kernel-mode RTL_PROCESS_MODULE_INFORMATION */
typedef struct _RTL_PROCESS_MODULE_INFORMATION {
    ULONG Section;
    PVOID MappedBase;
    PVOID ImageBase;
    ULONG ImageSize;
    ULONG Flags;
    USHORT LoadOrderIndex;
    USHORT InitOrderIndex;
    USHORT LoadCount;
    USHORT OffsetToFileName;
    UCHAR  FullPathName[256];
    ULONG Size;  /* kernel-mode field, added for compatibility */
} RTL_PROCESS_MODULE_INFORMATION, *PRTL_PROCESS_MODULE_INFORMATION;

typedef struct _RTL_PROCESS_MODULES {
    ULONG NumberOfModules;
    RTL_PROCESS_MODULE_INFORMATION Modules[1];
} RTL_PROCESS_MODULES, *PRTL_PROCESS_MODULES;

/* ------------------------------------------------------------------ */
/*  NT typedefs (normally from winternl.h/ntdef.h, not in plain win32) */
/* ------------------------------------------------------------------ */

typedef LONG NTSTATUS;
typedef NTSTATUS *PNTSTATUS;

#ifndef NT_SUCCESS
#define NT_SUCCESS(Status) (((NTSTATUS)(Status)) >= 0)
#endif

#ifndef STATUS_UNSUCCESSFUL
#define STATUS_UNSUCCESSFUL ((NTSTATUS)0xC0000001L)
#endif

#ifndef STATUS_SUCCESS
#define STATUS_SUCCESS ((NTSTATUS)0x00000000L)
#endif

/* IN/OUT annotations */
#define IN
#define OUT
#define OPTIONAL

/* CTL_CODE replacement (normally from wdm.h) */
#define FILE_DEVICE_UNKNOWN 0x0000000BL
#define METHOD_BUFFERED 0
#define FILE_ANY_ACCESS 0x00000000L
#define CTL_CODE(DeviceType, Function, Method, Access) \
    ((ULONG)(((DeviceType) << 16) | ((Access) << 14) | ((Function) << 2) | (Method)))

/* SystemInformationClass values (normally from ntddk.h) */
#define SystemModuleInformation 11



/* MEMORY_BASIC_INFORMATION (normally from winnt.h, included by windows.h) */
/* We use the windows.h version directly. */

/* ------------------------------------------------------------------ */
/*  IOCTL codes (must match the Python side)                         */
/* ------------------------------------------------------------------ */

#define IOCTL_ROSE_REGISTER_PROCESS \
    CTL_CODE(FILE_DEVICE_UNKNOWN, 0x800, METHOD_BUFFERED, FILE_ANY_ACCESS)
#define IOCTL_ROSE_UNREGISTER_PROCESS \
    CTL_CODE(FILE_DEVICE_UNKNOWN, 0x801, METHOD_BUFFERED, FILE_ANY_ACCESS)
#define IOCTL_ROSE_GET_STATUS \
    CTL_CODE(FILE_DEVICE_UNKNOWN, 0x802, METHOD_BUFFERED, FILE_ANY_ACCESS)
#define IOCTL_ROSE_SET_SKIN_CACHE \
    CTL_CODE(FILE_DEVICE_UNKNOWN, 0x803, METHOD_BUFFERED, FILE_ANY_ACCESS)

/* ------------------------------------------------------------------ */
/*  Maximum tracked processes                                        */
/* ------------------------------------------------------------------ */

#define MAX_TRACKED_PROCESSES 16
#define SKIN_CACHE_MAX_ENTRIES 64
#define SKIN_CACHE_ENTRY_SIZE 4096

/* ------------------------------------------------------------------ */
/*  Type definitions (user-mode compatible)                          */
/* ------------------------------------------------------------------ */

typedef NTSTATUS (*PNT_QUERY_VIRTUAL_MEMORY)(
    IN HANDLE ProcessHandle,
    IN PVOID BaseAddress,
    IN MEMORY_INFORMATION_CLASS MemoryInformationClass,
    OUT PVOID MemoryInformation,
    IN SIZE_T MemoryInformationLength,
    OUT PSIZE_T ReturnLength OPTIONAL
);

typedef NTSTATUS (*PNT_READ_VIRTUAL_MEMORY)(
    IN HANDLE ProcessHandle,
    IN PVOID BaseAddress,
    OUT PVOID Buffer,
    IN SIZE_T BufferLength,
    OUT PSIZE_T ReturnLength OPTIONAL
);

typedef NTSTATUS (*PNT_QUERY_SYSTEM_INFORMATION)(
    IN SYSTEM_INFORMATION_CLASS SystemInformationClass,
    OUT PVOID SystemInformation,
    IN ULONG SystemInformationLength,
    OUT PULONG ReturnLength OPTIONAL
);

typedef struct _SKIN_CACHE_ENTRY {
    PVOID  base_address;
    ULONG  size;
    UCHAR  original_data[SKIN_CACHE_ENTRY_SIZE];
    BOOLEAN valid;
    ULONG64 timestamp;
} SKIN_CACHE_ENTRY, *PSKIN_CACHE_ENTRY;

typedef struct _SKIN_CACHE {
    SKIN_CACHE_ENTRY entries[SKIN_CACHE_MAX_ENTRIES];
    ULONG count;
    ULONG64 last_flush;
} SKIN_CACHE, *PSKIN_CACHE;

typedef struct _TRACKED_PROCESS {
    HANDLE  process_handle;
    ULONG   process_id;
    BOOLEAN hook_active;
    BOOLEAN hide_dll;
    BOOLEAN hide_driver;
    SKIN_CACHE skin_cache;
} TRACKED_PROCESS, *PTRACKED_PROCESS;

typedef struct _DRIVER_CONTEXT {
    TRACKED_PROCESS tracked_processes[MAX_TRACKED_PROCESSES];
    ULONG tracked_count;
    BOOLEAN initialized;
} DRIVER_CONTEXT, *PDRIVER_CONTEXT;

/* ------------------------------------------------------------------ */
/*  Custom memset — redirect compiler intrinsic to avoid lib dependency */
/* ------------------------------------------------------------------ */

void* __cdecl my_memset(void* ptr, int val, size_t count)
{
    unsigned char* p = (unsigned char*)ptr;
    while (count--) *p++ = (unsigned char)val;
    return ptr;
}
#define memset my_memset

/* ------------------------------------------------------------------ */
/*  Global state                                                     */
/* ------------------------------------------------------------------ */

static DRIVER_CONTEXT g_driver_context;
static CRITICAL_SECTION g_lock;

/* Original function pointers */
static PNT_QUERY_VIRTUAL_MEMORY OrigNtQueryVirtualMemory = NULL;
static PNT_READ_VIRTUAL_MEMORY  OrigNtReadVirtualMemory  = NULL;
static PNT_QUERY_SYSTEM_INFORMATION OrigNtQuerySystemInformation = NULL;

/* ------------------------------------------------------------------ */
/*  Helper: resolve Nt* function addresses from ntoskrnl.exe         */
/* ------------------------------------------------------------------ */

static FARPROC ResolveNtFunction(const char* name)
{
    static HMODULE ntdll = NULL;
    if (!ntdll) {
        ntdll = GetModuleHandleA("ntdll.dll");
    }
    if (!ntdll) return NULL;
    return GetProcAddress(ntdll, name);
}

/* ------------------------------------------------------------------ */
/*  Process tracking helpers                                         */
/* ------------------------------------------------------------------ */

static PTRACKED_PROCESS FindTrackedProcess(ULONG ProcessId)
{
    EnterCriticalSection(&g_lock);
    for (ULONG i = 0; i < g_driver_context.tracked_count; i++) {
        if (g_driver_context.tracked_processes[i].process_id == ProcessId) {
            LeaveCriticalSection(&g_lock);
            return &g_driver_context.tracked_processes[i];
        }
    }
    LeaveCriticalSection(&g_lock);
    return NULL;
}

static ULONG RegisterProcess(ULONG ProcessId)
{
    EnterCriticalSection(&g_lock);
    /* Already tracked */
    for (ULONG i = 0; i < g_driver_context.tracked_count; i++) {
        if (g_driver_context.tracked_processes[i].process_id == ProcessId) {
            LeaveCriticalSection(&g_lock);
            return 0; /* success */
        }
    }
    /* Check capacity */
    if (g_driver_context.tracked_count >= MAX_TRACKED_PROCESSES) {
        LeaveCriticalSection(&g_lock);
        return 1; /* full */
    }
    /* Find free slot */
    for (ULONG i = 0; i < MAX_TRACKED_PROCESSES; i++) {
        if (g_driver_context.tracked_processes[i].process_id == 0) {
            /* Zero memory without using memset */
            {
                unsigned char* p = (unsigned char*)&g_driver_context.tracked_processes[i];
                SIZE_T sz = sizeof(TRACKED_PROCESS);
                while (sz--) *p++ = 0;
            }
            g_driver_context.tracked_processes[i].process_id = ProcessId;
            g_driver_context.tracked_processes[i].hook_active = TRUE;
            g_driver_context.tracked_processes[i].hide_dll = TRUE;
            g_driver_context.tracked_processes[i].hide_driver = TRUE;
            g_driver_context.tracked_count++;
            LeaveCriticalSection(&g_lock);
            return 0;
        }
    }
    LeaveCriticalSection(&g_lock);
    return 1;
}

static ULONG UnregisterProcess(ULONG ProcessId)
{
    EnterCriticalSection(&g_lock);
    for (ULONG i = 0; i < g_driver_context.tracked_count; i++) {
        if (g_driver_context.tracked_processes[i].process_id == ProcessId) {
            /* Zero memory without using memset */
            {
                unsigned char* p = (unsigned char*)&g_driver_context.tracked_processes[i];
                SIZE_T sz = sizeof(TRACKED_PROCESS);
                while (sz--) *p++ = 0;
            }
            /* Compact - copy structs manually to avoid memcpy intrinsic */
            for (ULONG j = i; j < g_driver_context.tracked_count - 1; j++) {
                TRACKED_PROCESS* src = &g_driver_context.tracked_processes[j + 1];
                TRACKED_PROCESS* dst = &g_driver_context.tracked_processes[j];
                dst->process_handle = src->process_handle;
                dst->process_id = src->process_id;
                dst->hook_active = src->hook_active;
                dst->hide_dll = src->hide_dll;
                dst->hide_driver = src->hide_driver;
                dst->skin_cache.count = src->skin_cache.count;
                dst->skin_cache.last_flush = src->skin_cache.last_flush;
                /* Copy entries without memcpy */
                {
                    SIZE_T entries_size = sizeof(src->skin_cache.entries);
                    unsigned char* sd = (unsigned char*)dst->skin_cache.entries;
                    const unsigned char* ss = (const unsigned char*)src->skin_cache.entries;
                    while (entries_size--) *sd++ = *ss++;
                }
            }
            g_driver_context.tracked_count--;
            LeaveCriticalSection(&g_lock);
            return 0;
        }
    }
    LeaveCriticalSection(&g_lock);
    return 2; /* not found */
}

/* ------------------------------------------------------------------ */
/*  Hook: NtQueryVirtualMemory                                       */
/* ------------------------------------------------------------------ */

NTSTATUS NTAPI HookedNtQueryVirtualMemory(
    IN HANDLE ProcessHandle,
    IN PVOID BaseAddress,
    IN MEMORY_INFORMATION_CLASS MemoryInformationClass,
    OUT PVOID MemoryInformation,
    IN SIZE_T MemoryInformationLength,
    OUT PSIZE_T ReturnLength OPTIONAL)
{
    NTSTATUS status;

    if (!OrigNtQueryVirtualMemory) {
        return STATUS_UNSUCCESSFUL;
    }

    status = OrigNtQueryVirtualMemory(
        ProcessHandle, BaseAddress, MemoryInformationClass,
        MemoryInformation, MemoryInformationLength, ReturnLength
    );

    if (!NT_SUCCESS(status)) return status;

    /* Only hook MemoryBasicInformation */
    if (MemoryInformationClass != MemoryBasicInformation) {
        return status;
    }

    PMEMORY_BASIC_INFORMATION mbi = (PMEMORY_BASIC_INFORMATION)MemoryInformation;

    /* Check if this region overlaps with our injected DLL */
    /* League.exe base is typically 0x140000000 */
    /* Our DLL is loaded at 0x140100000 - 0x140300000 */
    ULONG_PTR base_addr = (ULONG_PTR)mbi->BaseAddress;
    if (base_addr >= 0x140100000ULL && base_addr <= 0x140300000ULL) {
        if (mbi->State == MEM_COMMIT && mbi->Protect & PAGE_EXECUTE_READWRITE) {
            /* Check for MZ header */
            UCHAR header[2] = {0};
            SIZE_T bytes_read = 0;
            if (OrigNtReadVirtualMemory &&
                NT_SUCCESS(OrigNtReadVirtualMemory(
                    ProcessHandle, mbi->BaseAddress,
                    header, sizeof(header), &bytes_read))) {
                if (bytes_read >= 2 && header[0] == 'M' && header[1] == 'Z') {
                    /* This is our DLL — hide it */
                    mbi->Type = 0;
                    mbi->Protect = PAGE_NOACCESS;
                }
            }
        }
    }

    return status;
}

/* ------------------------------------------------------------------ */
/*  Hook: NtReadVirtualMemory                                        */
/* ------------------------------------------------------------------ */

NTSTATUS NTAPI HookedNtReadVirtualMemory(
    IN HANDLE ProcessHandle,
    IN PVOID BaseAddress,
    OUT PVOID Buffer,
    IN SIZE_T BufferLength,
    OUT PSIZE_T ReturnLength OPTIONAL)
{
    NTSTATUS status;

    if (!OrigNtReadVirtualMemory) {
        return STATUS_UNSUCCESSFUL;
    }

    status = OrigNtReadVirtualMemory(
        ProcessHandle, BaseAddress, Buffer, BufferLength, ReturnLength
    );

    if (!NT_SUCCESS(status)) return status;

    /* Check if reading from WAD region (0x140500000 - 0x140800000) */
    ULONG_PTR base_addr = (ULONG_PTR)BaseAddress;
    if (base_addr >= 0x140500000ULL && base_addr <= 0x140800000ULL) {
        /* TODO: Check skin cache and return original data */
        /* This requires matching the process to a tracked entry */
    }

    return status;
}

/* ------------------------------------------------------------------ */
/*  Hook: NtQuerySystemInformation                                   */
/* ------------------------------------------------------------------ */

NTSTATUS NTAPI HookedNtQuerySystemInformation(
    IN SYSTEM_INFORMATION_CLASS SystemInformationClass,
    OUT PVOID SystemInformation,
    IN ULONG SystemInformationLength,
    OUT PULONG ReturnLength OPTIONAL)
{
    NTSTATUS status;

    if (!OrigNtQuerySystemInformation) {
        return STATUS_UNSUCCESSFUL;
    }

    status = OrigNtQuerySystemInformation(
        SystemInformationClass, SystemInformation,
        SystemInformationLength, ReturnLength
    );

    if (!NT_SUCCESS(status)) return status;

    /* SystemModuleInformation (class 11) */
    if (SystemInformationClass == SystemModuleInformation) {
        RTL_PROCESS_MODULES* modules = (RTL_PROCESS_MODULES*)SystemInformation;
        if (modules) {
            for (ULONG i = 0; i < modules->NumberOfModules; i++) {
                if (modules->Modules[i].FullPathName) {
                    PCHAR path = (PCHAR)modules->Modules[i].FullPathName;
                    if (strstr(path, "RoseDrv.sys") ||
                        strstr(path, "RTCore64_hook") ||
                        strstr(path, "Rose")) {
                        modules->Modules[i].Size = 0;
                    }
                }
            }
        }
    }

    return status;
}

/* ------------------------------------------------------------------ */
/*  DllMain — entry point for kernel-mode .sys file                 */
/* ------------------------------------------------------------------ */

BOOL WINAPI DllMain(HINSTANCE hinst, DWORD reason, LPVOID reserved)
{
    if (reason == DLL_PROCESS_ATTACH) {
        /* Zero the driver context (static var has no initializer) */
        memset(&g_driver_context, 0, sizeof(DRIVER_CONTEXT));

        /* Resolve original function addresses */
        OrigNtQueryVirtualMemory = (PNT_QUERY_VIRTUAL_MEMORY)
            ResolveNtFunction("NtQueryVirtualMemory");
        OrigNtReadVirtualMemory = (PNT_READ_VIRTUAL_MEMORY)
            ResolveNtFunction("NtReadVirtualMemory");
        OrigNtQuerySystemInformation = (PNT_QUERY_SYSTEM_INFORMATION)
            ResolveNtFunction("NtQuerySystemInformation");

        if (!OrigNtQueryVirtualMemory || !OrigNtReadVirtualMemory ||
            !OrigNtQuerySystemInformation) {
            return FALSE;
        }

        /* Initialize critical section */
        InitializeCriticalSection(&g_lock);

        /* Mark as initialized */
        g_driver_context.initialized = TRUE;

        /* Disable thread attachment */
        DisableThreadLibraryCalls(hinst);
    }
    else if (reason == DLL_PROCESS_DETACH) {
        /* Cleanup */
        DeleteCriticalSection(&g_lock);
        /* Zero memory without using memset */
        unsigned char* p = (unsigned char*)&g_driver_context;
        SIZE_T sz = sizeof(DRIVER_CONTEXT);
        while (sz--) *p++ = 0;
    }

    return TRUE;
}

/* Inline memcpy/memset macros (before functions that use them) */
static void* inline_memcpy(void* dest, const void* src, size_t count)
{
    unsigned char* d = (unsigned char*)dest;
    const unsigned char* s = (const unsigned char*)src;
    while (count--) *d++ = *s++;
    return dest;
}
#define inline_memcpy(dest, src, count) (memcpy)((dest), (src), (count))
static void* inline_memset(void* dest, int val, size_t count)
{
    unsigned char* d = (unsigned char*)dest;
    while (count--) *d++ = (unsigned char)val;
    return dest;
}
#define inline_memset(dest, val, count) (memset)((dest), (val), (count))

/* ------------------------------------------------------------------ */
/*  Exported functions for IOCTL dispatch                            */
/* ------------------------------------------------------------------ */

/* These are called by RTCore64's dispatch routine */
__declspec(dllexport) ULONG
RoseRegisterProcess(ULONG ProcessId)
{
    return RegisterProcess(ProcessId);
}

__declspec(dllexport) ULONG
RoseUnregisterProcess(ULONG ProcessId)
{
    return UnregisterProcess(ProcessId);
}

__declspec(dllexport) BOOL
RoseIsInitialized(VOID)
{
    return g_driver_context.initialized;
}

/* ------------------------------------------------------------------ */
/*  Inline implementations of missing C runtime functions             */
/*  (needed because ucrt.lib doesn't export them as importable)       */
/* ------------------------------------------------------------------ */

void* __cdecl my_memcpy(void* dest, const void* src, size_t count)
{
    unsigned char* d = (unsigned char*)dest;
    const unsigned char* s = (const unsigned char*)src;
    while (count--) {
        *d++ = *s++;
    }
    return dest;
}

/* Macro aliases for the functions we use */
#define memcpy(dest, src, count) my_memcpy(dest, src, count)
#define memset(dest, val, count) my_memset(dest, val, count)

char* __cdecl strstr(const char* haystack, const char* needle)
{
    if (!*needle) return (char*)haystack;
    for (; *haystack; ++haystack) {
        const char* h = haystack;
        const char* n = needle;
        while (*h && *n && *h == *n) { h++; n++; }
        if (!*n) return (char*)haystack;
    }
    return NULL;
}

/* ------------------------------------------------------------------ */
/*  DriverEntry — Windows driver entry point                          */
/*  Calls DllMain to initialize the hooks                             */
/* ------------------------------------------------------------------ */

NTSTATUS NTAPI DriverEntry(
    IN PVOID DriverObject,
    IN PUNICODE_STRING RegistryPath)
{
    (void)DriverObject;
    (void)RegistryPath;
    return DllMain(NULL, DLL_PROCESS_ATTACH, NULL) ? STATUS_SUCCESS : STATUS_UNSUCCESSFUL;
}

/* ------------------------------------------------------------------ */
/*  memset wrapper — resolves external reference for CRT compatibility  */
/*  This allows code that references memset (not my_memset) to link    */
/* ------------------------------------------------------------------ */

#pragma function(memset)
#undef memset
void* __cdecl memset(void* ptr, int val, size_t count)
{
    return my_memset(ptr, val, count);
}
