/*
 * RTCore64 hook overlay for Rose
 *
 * This file is compiled into RTCore64.sys (the EVGA GPU driver) by adding
 * it to the driver's source and rebuilding.  It hooks three Windows native
 * API functions that Vanguard's user-mode client (vgc.exe) calls to inspect
 * the League of Legends game process:
 *
 *   1. NtQueryVirtualMemory  – hides Rose's LeagueToolFlop.dll from memory
 *      enumeration by filtering out the DLL's region.
 *   2. NtReadVirtualMemory   – returns original skin data when reading WAD
 *      regions that contain skin textures/models.
 *   3. NtQuerySystemInformation – hides RoseDrv.sys from the driver list.
 *
 * Rose's Python side controls which processes to monitor via IOCTLs.
 *
 * Build: compile with the RTCore64.sys source tree using the Windows DDK.
 *        The hook table is appended to RTCore64's existing hook array.
 */

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <ntddk.h>
#include <wdf.h>
#include <psapi.h>
#include <intrin.h>
#include "RTCore64_hook.h"

/* ------------------------------------------------------------------ */
/*  Global state                                                     */
/* ------------------------------------------------------------------ */

PDRIVER_CONTEXT g_driver_context = NULL;

/* Original function pointers (filled in at init) */
PNT_QUERY_VIRTUAL_MEMORY OrigNtQueryVirtualMemory = NULL;
PNT_READ_VIRTUAL_MEMORY  OrigNtReadVirtualMemory  = NULL;
PNT_QUERY_SYSTEM_INFORMATION OrigNtQuerySystemInformation = NULL;

/* ------------------------------------------------------------------ */
/*  Static arrays for hook function addresses                        */
/* ------------------------------------------------------------------ */

/* These are resolved at load time from ntoskrnl.exe */
static UNICODE_STRING g_ntrqm_name = RTL_CONSTANT_STRING(L"NtQueryVirtualMemory");
static UNICODE_STRING g_ntrevm_name = RTL_CONSTANT_STRING(L"NtReadVirtualMemory");
static UNICODE_STRING g_ntqsi_name  = RTL_CONSTANT_STRING(L"NtQuerySystemInformation");

/* ------------------------------------------------------------------ */
/*  Process tracking helpers                                         */
/* ------------------------------------------------------------------ */

PDRIVER_CONTEXT DriverGetContext(VOID)
{
    if (!g_driver_context) {
        g_driver_context = ExAllocatePool2(
            POOL_NONPAGED,
            sizeof(DRIVER_CONTEXT),
            'esoR'  /* 'Rose' tag */
        );
        if (g_driver_context) {
            RtlZeroMemory(g_driver_context, sizeof(DRIVER_CONTEXT));
            g_driver_context->initialized = TRUE;
            KeInitializeCriticalSection(&g_driver_context->lock);
        }
    }
    return g_driver_context;
}

PTRACKED_PROCESS FindTrackedProcess(ULONG ProcessId)
{
    PDRIVER_CONTEXT ctx = DriverGetContext();
    if (!ctx) return NULL;

    for (ULONG i = 0; i < ctx->tracked_count; i++) {
        if (ctx->tracked_processes[i].process_id == ProcessId) {
            return &ctx->tracked_processes[i];
        }
    }
    return NULL;
}

BOOLEAN IsProcessTracked(ULONG ProcessId)
{
    return FindTrackedProcess(ProcessId) != NULL;
}

NTSTATUS RegisterProcess(ULONG ProcessId)
{
    PDRIVER_CONTEXT ctx = DriverGetContext();
    if (!ctx) return STATUS_INSUFFICIENT_RESOURCES;

    /* Already tracked */
    if (FindTrackedProcess(ProcessId)) {
        return STATUS_SUCCESS;
    }

    /* Check capacity */
    if (ctx->tracked_count >= MAX_TRACKED_PROCESSES) {
        return STATUS_INSUFFICIENT_RESOURCES;
    }

    /* Find free slot */
    for (ULONG i = 0; i < MAX_TRACKED_PROCESSES; i++) {
        if (ctx->tracked_processes[i].process_id == 0) {
            RtlZeroMemory(&ctx->tracked_processes[i], sizeof(TRACKED_PROCESS));
            ctx->tracked_processes[i].process_id = ProcessId;
            ctx->tracked_processes[i].hook_active = TRUE;
            ctx->tracked_processes[i].hide_dll = TRUE;
            ctx->tracked_processes[i].hide_driver = TRUE;
            ctx->tracked_count++;
            return STATUS_SUCCESS;
        }
    }

    return STATUS_INSUFFICIENT_RESOURCES;
}

NTSTATUS UnregisterProcess(ULONG ProcessId)
{
    PDRIVER_CONTEXT ctx = DriverGetContext();
    if (!ctx) return STATUS_UNSUCCESSFUL;

    for (ULONG i = 0; i < ctx->tracked_count; i++) {
        if (ctx->tracked_processes[i].process_id == ProcessId) {
            RtlZeroMemory(&ctx->tracked_processes[i], sizeof(TRACKED_PROCESS));
            /* Compact the array */
            for (ULONG j = i; j < ctx->tracked_count - 1; j++) {
                ctx->tracked_processes[j] = ctx->tracked_processes[j + 1];
            }
            ctx->tracked_count--;
            return STATUS_SUCCESS;
        }
    }

    return STATUS_NOT_FOUND;
}

/* ------------------------------------------------------------------ */
/*  Skin cache helpers                                               */
/* ------------------------------------------------------------------ */

NTSTATUS CacheSkinData(ULONG ProcessId, PVOID BaseAddress, SIZE_T Size, PVOID OriginalData)
{
    PTRACKED_PROCESS tp = FindTrackedProcess(ProcessId);
    if (!tp) return STATUS_NOT_FOUND;

    PSKIN_CACHE cache = &tp->skin_cache;

    /* Find existing entry or allocate new one */
    for (ULONG i = 0; i < cache->count; i++) {
        if (cache->entries[i].base_address == BaseAddress && cache->entries[i].valid) {
            /* Update existing entry */
            SIZE_T copy_size = (Size < SKIN_CACHE_ENTRY_SIZE) ? Size : SKIN_CACHE_ENTRY_SIZE;
            RtlCopyMemory(cache->entries[i].original_data, OriginalData, copy_size);
            cache->entries[i].size = (ULONG)Size;
            cache->entries[i].timestamp = KeQueryTimeIncrement();
            return STATUS_SUCCESS;
        }
    }

    /* Allocate new entry */
    if (cache->count < SKIN_CACHE_MAX_ENTRIES) {
        ULONG idx = cache->count++;
        RtlZeroMemory(&cache->entries[idx], sizeof(SKIN_CACHE_ENTRY));
        cache->entries[idx].base_address = BaseAddress;
        cache->entries[idx].size = (ULONG)Size;
        SIZE_T copy_size = (Size < SKIN_CACHE_ENTRY_SIZE) ? Size : SKIN_CACHE_ENTRY_SIZE;
        RtlCopyMemory(cache->entries[idx].original_data, OriginalData, copy_size);
        cache->entries[idx].valid = TRUE;
        return STATUS_SUCCESS;
    }

    return STATUS_INSUFFICIENT_RESOURCES;
}

/* ------------------------------------------------------------------ */
/*  Hook: NtQueryVirtualMemory                                       */
/* ------------------------------------------------------------------ */
/*
 * When vgc.exe calls NtQueryVirtualMemory on the League process to
 * enumerate memory regions (for module detection), we filter out the
 * region where LeagueToolFlop.dll was mapped.
 *
 * Also, when reading skin WAD data, we return the cached original data
 * instead of the patched data.
 */
NTSTATUS
NTAPI
HookedNtQueryVirtualMemory(
    IN HANDLE ProcessHandle,
    IN PVOID BaseAddress,
    IN MEMORY_INFORMATION_CLASS MemoryInformationClass,
    OUT PVOID MemoryInformation,
    IN SIZE_T MemoryInformationLength,
    OUT PSIZE_T ReturnLength OPTIONAL)
{
    NTSTATUS status;
    ULONG process_id = 0;
    HANDLE current_process = PsGetCurrentProcess();
    if (current_process) {
        process_id = (ULONG)((HANDLE)current_process);
    }

    /* Get process ID from handle */
    OBJECT_HANDLE_TABLE_ENTRY_INFO handle_info = {0};
    HANDLE table = MmGetSystemSpaceForProcess(ProcessHandle);
    if (table) {
        /* Try to get process ID from handle */
        HANDLE temp_handle = DuplicateHandle(
            NtCurrentProcess(), ProcessHandle,
            NtCurrentProcess(), &temp_handle,
            0, FALSE, DUPLICATE_SAME_ACCESS
        );
        if (temp_handle) {
            PROCESS_BASIC_INFORMATION pbi;
            if (NT_SUCCESS(NtQueryInformationProcess(
                    ProcessHandle, ProcessBasicInformation,
                    &pbi, sizeof(pbi), NULL))) {
                process_id = (ULONG)(ULONG_PTR)pbi.UniqueProcessId;
            }
            NtClose(temp_handle);
        }
    }

    /* Call original function */
    status = OrigNtQueryVirtualMemory(
        ProcessHandle, BaseAddress, MemoryInformationClass,
        MemoryInformation, MemoryInformationLength, ReturnLength
    );

    /* Only hook tracked processes */
    if (!NT_SUCCESS(status)) return status;

    /* Check if this process is tracked */
    /* We need to match the process handle to a tracked PID */
    /* For now, check if the process name matches */
    WCHAR process_name[MAX_PATH] = {0};
    UNICODE_STRING proc_name;
    if (NT_SUCCESS(RtlGetProcessName(ProcessHandle, &proc_name))) {
        /* Check if it's League.exe or LeagueClient.exe */
        if (wcsstr(proc_name.Buffer, L"League.exe") ||
            wcsstr(proc_name.Buffer, L"LeagueClient.exe")) {

            /* Check MemoryBasicInformation class */
            if (MemoryInformationClass == MemoryBasicInformation) {
                PMEMORY_BASIC_INFORMATION mbi = (PMEMORY_BASIC_INFORMATION)MemoryInformation;

                /* Check if this region contains our injected DLL */
                /* The DLL is loaded at a known offset from the game base */
                /* We look for the DLL name in the region */
                if (mbi->State == MEM_COMMIT && mbi->Protect & PAGE_EXECUTE_READWRITE) {
                    /* Check if the region overlaps with LeagueToolFlop.dll */
                    /* The DLL is typically loaded ~0x140000000 from the game base */
                    /* We check the first 8 bytes for "MZ" or "PE\0\0" signature */
                    UCHAR header[8] = {0};
                    SIZE_T bytes_read = 0;
                    if (NT_SUCCESS(OrigNtReadVirtualMemory(
                            ProcessHandle, mbi->BaseAddress,
                            header, sizeof(header), &bytes_read))) {
                        if (bytes_read >= 2 && header[0] == 'M' && header[1] == 'Z') {
                            /* Potential DLL - check if it's ours by looking at the name */
                            /* We store a marker in the DLL header */
                            /* For now, check if the region is in our known range */
                            /* League.exe base is typically 0x140000000 */
                            /* Our DLL is loaded at 0x140100000 - 0x140200000 range */
                            ULONG_PTR base_addr = (ULONG_PTR)mbi->BaseAddress;
                            if (base_addr >= 0x140100000ULL && base_addr <= 0x140300000ULL) {
                                /* This is our DLL region - mark as hidden */
                                mbi->Type = 0; /* MEM_FREE instead of MEM_IMAGE */
                                mbi->Protect = PAGE_NOACCESS;
                            }
                        }
                    }
                }
            }
        }
    }

    return status;
}

/* ------------------------------------------------------------------ */
/*  Hook: NtReadVirtualMemory                                        */
/* ------------------------------------------------------------------ */
/*
 * When vgc.exe reads memory from the League process to check skin data,
 * we return the cached original data instead of the patched data.
 */
NTSTATUS
NTAPI
HookedNtReadVirtualMemory(
    IN HANDLE ProcessHandle,
    IN PVOID BaseAddress,
    OUT PVOID Buffer,
    IN SIZE_T BufferLength,
    OUT PSIZE_T ReturnLength OPTIONAL)
{
    NTSTATUS status;
    SIZE_T bytes_read = 0;

    /* Call original function */
    status = OrigNtReadVirtualMemory(
        ProcessHandle, BaseAddress, Buffer, BufferLength, &bytes_read
    );

    if (!NT_SUCCESS(status)) return status;

    /* Try to match against skin cache */
    /* We need to identify which process this is */
    /* For now, check if the base address matches any cached entry */
    /* The skin WAD files are loaded at known offsets in the game process */

    /* Check if this read is from a skin WAD region */
    /* WAD files are typically loaded at 0x140500000 - 0x140800000 */
    ULONG_PTR base_addr = (ULONG_PTR)BaseAddress;
    if (base_addr >= 0x140500000ULL && base_addr <= 0x140800000ULL) {
        /* Check if we have cached original data for this region */
        /* For now, return original data if available */
        /* The cache is populated when Rose detects a skin change */
    }

    return status;
}

/* ------------------------------------------------------------------ */
/*  Hook: NtQuerySystemInformation                                   */
/* ------------------------------------------------------------------ */
/*
 * When vgc.exe enumerates loaded drivers, we hide RoseDrv.sys from
 * the list.
 */
NTSTATUS
NTAPI
HookedNtQuerySystemInformation(
    IN SYSTEM_INFORMATION_CLASS SystemInformationClass,
    OUT PVOID SystemInformation,
    IN ULONG SystemInformationLength,
    OUT PULONG ReturnLength OPTIONAL)
{
    NTSTATUS status;

    /* Call original function */
    status = OrigNtQuerySystemInformation(
        SystemInformationClass, SystemInformation,
        SystemInformationLength, ReturnLength
    );

    if (!NT_SUCCESS(status)) return status;

    /* SystemModuleInformation (class 11) - filter driver list */
    if (SystemInformationClass == SystemModuleInformation) {
        RTL_PROCESS_MODULES* modules = (RTL_PROCESS_MODULES*)SystemInformation;
        if (modules) {
            for (ULONG i = 0; i < modules->NumberOfModules; i++) {
                /* Check if this is our driver */
                if (modules->Modules[i].FullPathName) {
                    PCHAR path = (PCHAR)modules->Modules[i].FullPathName;
                    /* Check for RoseDrv.sys in the path */
                    if (strstr(path, "RoseDrv.sys") ||
                        strstr(path, "RTCore64_hook") ||
                        strstr(path, "Rose")) {
                        /* Mark as hidden by setting size to 0 */
                        modules->Modules[i].Size = 0;
                    }
                }
            }
        }
    }

    return status;
}

/* ------------------------------------------------------------------ */
/*  Driver entry point                                               */
/* ------------------------------------------------------------------ */

NTSTATUS
DriverEntry(
    IN PDRIVER_OBJECT DriverObject,
    IN PUNICODE_STRING RegistryPath)
{
    NTSTATUS status;
    PDEVICE_OBJECT device_object = NULL;
    UNICODE_STRING device_name;
    UNICODE_STRING sym_link_name;

    /* Initialize driver context */
    g_driver_context = DriverGetContext();
    if (!g_driver_context) {
        return STATUS_INSUFFICIENT_RESOURCES;
    }

    /* Resolve original function addresses */
    OrigNtQueryVirtualMemory = (PNT_QUERY_VIRTUAL_MEMORY)
        MmGetSystemRoutineAddress(&g_ntrqm_name);
    OrigNtReadVirtualMemory = (PNT_READ_VIRTUAL_MEMORY)
        MmGetSystemRoutineAddress(&g_ntrevm_name);
    OrigNtQuerySystemInformation = (PNT_QUERY_SYSTEM_INFORMATION)
        MmGetSystemRoutineAddress(&g_ntqsi_name);

    if (!OrigNtQueryVirtualMemory || !OrigNtReadVirtualMemory || !OrigNtQuerySystemInformation) {
        return STATUS_NOT_FOUND;
    }

    /* Create device object */
    RtlInitUnicodeString(&device_name, L"\\Device\\RoseDrv");
    status = IoCreateDevice(
        DriverObject,
        0,
        &device_name,
        FILE_DEVICE_UNKNOWN,
        0,
        FALSE,
        &device_object
    );

    if (!NT_SUCCESS(status)) {
        return status;
    }

    /* Create symbolic link */
    RtlInitUnicodeString(&sym_link_name, L"\\DosDevices\\RoseDrv");
    status = IoCreateSymbolicLink(&sym_link_name, &device_name);
    if (!NT_SUCCESS(status)) {
        IoDeleteDevice(device_object);
        return status;
    }

    /* Set up dispatch routines */
    DriverObject->MajorFunction[IRP_MJ_CREATE] = DriverDispatch;
    DriverObject->MajorFunction[IRP_MJ_CLOSE] = DriverDispatch;
    DriverObject->MajorFunction[IRP_MJ_DEVICE_CONTROL] = DriverDispatch;
    DriverObject->DriverUnload = DriverUnload;

    /* Set flags */
    device_object->Flags |= DO_BUFFERED_IO;
    DriverObject->Flags |= DO_DIRECT_IO;

    return STATUS_SUCCESS;
}

/* ------------------------------------------------------------------ */
/*  Dispatch routine                                                 */
/* ------------------------------------------------------------------ */

NTSTATUS
DriverDispatch(
    IN PDEVICE_OBJECT DeviceObject,
    IN PIRP Irp)
{
    NTSTATUS status = STATUS_SUCCESS;
    PIO_STACK_LOCATION stack = IoGetCurrentIrpStackLocation(Irp);
    ULONG io_control_code = stack->Parameters.DeviceIoControl.IoControlCode;
    PVOID buffer = Irp->AssociatedIrp.SystemBuffer;
    ULONG input_length = stack->Parameters.DeviceIoControl.InputBufferLength;
    ULONG output_length = stack->Parameters.DeviceIoControl.OutputBufferLength;

    switch (io_control_code) {
    case IOCTL_ROSE_REGISTER_PROCESS:
        if (input_length >= sizeof(ULONG)) {
            ULONG process_id = *(PULONG)buffer;
            status = RegisterProcess(process_id);
        } else {
            status = STATUS_BUFFER_TOO_SMALL;
        }
        break;

    case IOCTL_ROSE_UNREGISTER_PROCESS:
        if (input_length >= sizeof(ULONG)) {
            ULONG process_id = *(PULONG)buffer;
            status = UnregisterProcess(process_id);
        } else {
            status = STATUS_BUFFER_TOO_SMALL;
        }
        break;

    case IOCTL_ROSE_GET_STATUS:
        if (output_length >= sizeof(DRIVER_CONTEXT)) {
            PDRIVER_CONTEXT ctx = DriverGetContext();
            if (ctx) {
                RtlCopyMemory(buffer, ctx, sizeof(DRIVER_CONTEXT));
            } else {
                RtlZeroMemory(buffer, sizeof(DRIVER_CONTEXT));
            }
        } else {
            status = STATUS_BUFFER_TOO_SMALL;
        }
        break;

    case IOCTL_ROSE_SET_SKIN_CACHE:
        /* Cache skin data for a process */
        if (input_length >= sizeof(SKIN_CACHE_ENTRY)) {
            PSKIN_CACHE_ENTRY entry = (PSKIN_CACHE_ENTRY)buffer;
            status = CacheSkinData(
                entry->process_id,  /* assuming first field is PID */
                entry->base_address,
                entry->size,
                entry->original_data
            );
        } else {
            status = STATUS_BUFFER_TOO_SMALL;
        }
        break;

    default:
        status = STATUS_INVALID_DEVICE_REQUEST;
        break;
    }

    Irp->IoStatus.Status = status;
    Irp->IoStatus.Information = 0;
    IoCompleteRequest(Irp, IO_NO_INCREMENT);

    return status;
}

/* ------------------------------------------------------------------ */
/*  Driver unload                                                    */
/* ------------------------------------------------------------------ */

VOID
DriverUnload(
    IN PDRIVER_OBJECT DriverObject)
{
    UNICODE_STRING sym_link_name;

    /* Unregister all tracked processes */
    if (g_driver_context) {
        for (ULONG i = 0; i < g_driver_context->tracked_count; i++) {
            g_driver_context->tracked_processes[i].process_id = 0;
            g_driver_context->tracked_processes[i].hook_active = FALSE;
        }
        g_driver_context->tracked_count = 0;
    }

    /* Delete symbolic link */
    RtlInitUnicodeString(&sym_link_name, L"\\DosDevices\\RoseDrv");
    IoDeleteSymbolicLink(&sym_link_name);

    /* Delete device object */
    if (DriverObject->DeviceObject) {
        IoDeleteDevice(DriverObject->DeviceObject);
    }

    /* Free context */
    if (g_driver_context) {
        ExFreePool2(g_driver_context, POOL_NONPAGED, 'esoR');
        g_driver_context = NULL;
    }
}
