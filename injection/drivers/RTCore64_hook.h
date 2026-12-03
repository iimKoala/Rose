/*
 * RTCore64 hook overlay header
 *
 * Hooks exposed by RTCore64.sys that we use to blind Vanguard's user-mode
 * client (vgc.exe).  The hooks are registered with the driver's own internal
 * callback system and fire before the original function executes.
 *
 * Target functions:
 *   - NtQueryVirtualMemory  (hide Rose DLL from module enumeration)
 *   - NtReadVirtualMemory   (return original skin data)
 *   - NtQuerySystemInformation (hide RoseDrv.sys from driver list)
 *
 * The hooks are applied per-process when Rose tells the driver which PIDs
 * to monitor via IOCTL.
 */

#pragma once

#include <ntddk.h>
#include <wdf.h>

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
/*  Driver name (must match Rose's DriverManager)                    */
/* ------------------------------------------------------------------ */

#define DRIVER_NAME L"RoseDrv"

/* ------------------------------------------------------------------ */
/*  Maximum tracked processes                                        */
/* ------------------------------------------------------------------ */

#define MAX_TRACKED_PROCESSES 16

/* ------------------------------------------------------------------ */
/*  Skin data cache (per-process)                                    */
/* ------------------------------------------------------------------ */

#define SKIN_CACHE_MAX_ENTRIES 64
#define SKIN_CACHE_ENTRY_SIZE 4096

typedef struct _SKIN_CACHE_ENTRY {
    PVOID  base_address;   /* 0x00 */
    ULONG  size;           /* 0x08 */
    UCHAR  original_data[SKIN_CACHE_ENTRY_SIZE]; /* 0x10 */
    BOOLEAN valid;         /* 0x1010 */
    ULONG64 timestamp;     /* 0x1011 */
} SKIN_CACHE_ENTRY, *PSKIN_CACHE_ENTRY;

typedef struct _SKIN_CACHE {
    SKIN_CACHE_ENTRY entries[SKIN_CACHE_MAX_ENTRIES];
    ULONG count;
    ULONG64 last_flush;
} SKIN_CACHE, *PSKIN_CACHE;

/* ------------------------------------------------------------------ */
/*  Per-process hook state                                           */
/* ------------------------------------------------------------------ */

typedef struct _TRACKED_PROCESS {
    HANDLE  process_handle;    /* 0x00 */
    ULONG   process_id;        /* 0x08 */
    BOOLEAN hook_active;       /* 0x0C */
    BOOLEAN hide_dll;          /* 0x0D */
    BOOLEAN hide_driver;       /* 0x0E */
    SKIN_CACHE skin_cache;     /* 0x10 */
    LIST_ENTRY list_entry;     /* for tracking */
} TRACKED_PROCESS, *PTRACKED_PROCESS;

/* ------------------------------------------------------------------ */
/*  Driver extension context                                         */
/* ------------------------------------------------------------------ */

typedef struct _DRIVER_CONTEXT {
    TRACKED_PROCESS tracked_processes[MAX_TRACKED_PROCESSES];
    ULONG tracked_count;
    ULONG active_hooks;
    BOOLEAN initialized;
    CRITICAL_SECTION lock;
} DRIVER_CONTEXT, *PDRIVER_CONTEXT;

/* ------------------------------------------------------------------ */
/*  Global state                                                     */
/* ------------------------------------------------------------------ */

extern PDRIVER_CONTEXT g_driver_context;

/* ------------------------------------------------------------------ */
/*  Hook function pointers (original functions)                      */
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

/* Original function pointers */
extern PNT_QUERY_VIRTUAL_MEMORY OrigNtQueryVirtualMemory;
extern PNT_READ_VIRTUAL_MEMORY  OrigNtReadVirtualMemory;
extern PNT_QUERY_SYSTEM_INFORMATION OrigNtQuerySystemInformation;

/* ------------------------------------------------------------------ */
/*  Hooked function prototypes                                       */
/* ------------------------------------------------------------------ */

NTSTATUS
NTAPI
HookedNtQueryVirtualMemory(
    IN HANDLE ProcessHandle,
    IN PVOID BaseAddress,
    IN MEMORY_INFORMATION_CLASS MemoryInformationClass,
    OUT PVOID MemoryInformation,
    IN SIZE_T MemoryInformationLength,
    OUT PSIZE_T ReturnLength OPTIONAL
);

NTSTATUS
NTAPI
HookedNtReadVirtualMemory(
    IN HANDLE ProcessHandle,
    IN PVOID BaseAddress,
    OUT PVOID Buffer,
    IN SIZE_T BufferLength,
    OUT PSIZE_T ReturnLength OPTIONAL
);

NTSTATUS
NTAPI
HookedNtQuerySystemInformation(
    IN SYSTEM_INFORMATION_CLASS SystemInformationClass,
    OUT PVOID SystemInformation,
    IN ULONG SystemInformationLength,
    OUT PULONG ReturnLength OPTIONAL
);

/* ------------------------------------------------------------------ */
/*  Utility prototypes                                               */
/* ------------------------------------------------------------------ */

PDRIVER_CONTEXT
DriverGetContext(VOID);

NTSTATUS
RegisterProcess(
    IN ULONG ProcessId
);

NTSTATUS
UnregisterProcess(
    IN ULONG ProcessId
);

NTSTATUS
CacheSkinData(
    IN ULONG ProcessId,
    IN PVOID BaseAddress,
    IN SIZE_T Size,
    IN PVOID OriginalData
);

NTSTATUS
FlushSkinCache(
    IN ULONG ProcessId
);

PTRACKED_PROCESS
FindTrackedProcess(
    IN ULONG ProcessId
);

BOOLEAN
IsProcessTracked(
    IN ULONG ProcessId
);

VOID
DriverUnload(
    IN PDRIVER_OBJECT DriverObject
);

NTSTATUS
DriverDispatch(
    IN PDEVICE_OBJECT DeviceObject,
    IN PIRP Irp
);
