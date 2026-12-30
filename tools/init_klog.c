#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>

/* Real-time PID-1 /dev/kmsg logger to Xiaomi vili /dev/block/by-name/oops (sda15: 8, 15).
 * Streams up to 4 MiB (inside 16 MiB oops partition) from PID 1 start across switch_root.
 */
static void run_logger(void) {
    mkdir("/dev", 0755);
    mknod("/dev/kmsg", S_IFCHR | 0600, makedev(1, 11));
    mknod("/dev/klog_blk", S_IFBLK | 0600, makedev(8, 15));

    int kfd = open("/dev/kmsg", O_RDONLY);
    int bfd = -1;
    for (int i = 0; i < 200 && bfd < 0; i++) {
        bfd = open("/dev/klog_blk", O_WRONLY | O_SYNC);
        if (bfd < 0) usleep(10000);
    }
    if (kfd < 0 || bfd < 0) _exit(1);

    /* Skip early kernel messages before PID 1 so we stay 100% real-time with init. */
    lseek(kfd, 0, SEEK_END);

    static char page[4096];
    static char buf[2048];
    off_t blk_off = 0;
    size_t pos = 0;
    memset(page, 0, sizeof(page));
    memcpy(page, "KLOG4_REALTIME_INIT\n", 20);
    pos = 20;
    (void)pwrite(bfd, page, sizeof(page), 0);

    for (;;) {
        ssize_t n = read(kfd, buf, sizeof(buf) - 1);
        if (n <= 0) {
            if (errno == EPIPE) continue;
            usleep(2000);
            continue;
        }
        buf[n] = '\0';
        for (ssize_t i = 0; i < n; i++) {
            page[pos++] = buf[i];
            if (pos == sizeof(page)) {
                (void)pwrite(bfd, page, sizeof(page), blk_off);
                blk_off += sizeof(page);
                if (blk_off >= 4 * 1024 * 1024) _exit(0);
                memset(page, 0, sizeof(page));
                pos = 0;
            }
        }
        if (pos > 0) {
            (void)pwrite(bfd, page, sizeof(page), blk_off);
        }
    }
}

int main(int argc, char **argv, char **envp) {
    (void)argc;
    pid_t pid = fork();
    if (pid == 0) {
        setsid();
        run_logger();
        _exit(0);
    }
    usleep(100000); /* Let logger open /dev/kmsg, seek to end, and open sda15 */
    execve("/init.real", argv, envp);
    _exit(127);
}
