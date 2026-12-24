// SPDX-FileCopyrightText: 2026 Dennis Burgermeister
// SPDX-License-Identifier: GPL-3.0-or-later

/* A virtual touchscreen for the emulator, so gestures can be driven.
 *
 * Writing to /dev/input/eventN does nothing -- evdev's write() only takes
 * force-feedback uploads -- and the emulator has no Python, so this is a
 * small C program instead: it creates a device of its own through
 * /dev/uinput, which lipstick picks up through udev like any other
 * touchscreen.
 *
 *   vtouch tap  X Y
 *   vtouch drag X1 Y1 X2 Y2 [hold_ms]
 *   vtouch type "text"
 *
 * `type` is a second device, a keyboard -- because a text field is the one
 * thing taps cannot reach: an address typed on the on-screen keyboard is
 * fifty taps and a layout switch per symbol. Keys go to whatever has focus,
 * so tap the field first. US layout, printable ASCII.
 */
#include <fcntl.h>
#include <linux/uinput.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static int fd;

static void emit(int type, int code, int value)
{
    struct input_event ev;
    memset(&ev, 0, sizeof(ev));
    ev.type = type;
    ev.code = code;
    ev.value = value;
    if (write(fd, &ev, sizeof(ev)) != sizeof(ev)) {
        perror("write");
    }
}

static void sync_report(void) { emit(EV_SYN, SYN_REPORT, 0); }

static void at(int x, int y)
{
    emit(EV_ABS, ABS_MT_SLOT, 0);
    emit(EV_ABS, ABS_MT_POSITION_X, x);
    emit(EV_ABS, ABS_MT_POSITION_Y, y);
    emit(EV_ABS, ABS_X, x);
    emit(EV_ABS, ABS_Y, y);
}

static void down(int x, int y)
{
    emit(EV_ABS, ABS_MT_SLOT, 0);
    emit(EV_ABS, ABS_MT_TRACKING_ID, 1);
    at(x, y);
    emit(EV_KEY, BTN_TOUCH, 1);
    sync_report();
}

static void up(void)
{
    emit(EV_ABS, ABS_MT_SLOT, 0);
    emit(EV_ABS, ABS_MT_TRACKING_ID, -1);
    emit(EV_KEY, BTN_TOUCH, 0);
    sync_report();
}

/* The printable ASCII a URL or a name is made of, as US-layout keys.
   Index is the character, value is the keycode; `shifted` says whether
   the character needs shift held. Everything not listed is skipped
   rather than guessed at. */
static int keycode_of(unsigned char c, int *shifted)
{
    static const char *lower = "abcdefghijklmnopqrstuvwxyz";
    static const char *upper = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
    static const int letters[] = {
        KEY_A, KEY_B, KEY_C, KEY_D, KEY_E, KEY_F, KEY_G, KEY_H, KEY_I, KEY_J, KEY_K, KEY_L, KEY_M,
        KEY_N, KEY_O, KEY_P, KEY_Q, KEY_R, KEY_S, KEY_T, KEY_U, KEY_V, KEY_W, KEY_X, KEY_Y, KEY_Z,
    };
    static const char *digits = "0123456789";
    static const int digit_keys[] = {
        KEY_0, KEY_1, KEY_2, KEY_3, KEY_4, KEY_5, KEY_6, KEY_7, KEY_8, KEY_9,
    };
    /* character, keycode, shift */
    static const struct { char c; int key; int shift; } punctuation[] = {
        { ' ', KEY_SPACE, 0 },      { '.', KEY_DOT, 0 },         { ',', KEY_COMMA, 0 },
        { '-', KEY_MINUS, 0 },      { '_', KEY_MINUS, 1 },       { '/', KEY_SLASH, 0 },
        { '?', KEY_SLASH, 1 },      { ':', KEY_SEMICOLON, 1 },   { ';', KEY_SEMICOLON, 0 },
        { '=', KEY_EQUAL, 0 },      { '+', KEY_EQUAL, 1 },       { '&', KEY_7, 1 },
        { '%', KEY_5, 1 },          { '#', KEY_3, 1 },           { '@', KEY_2, 1 },
        { '!', KEY_1, 1 },          { '~', KEY_GRAVE, 1 },       { '*', KEY_8, 1 },
        { '(', KEY_9, 1 },          { ')', KEY_0, 1 },           { '\'', KEY_APOSTROPHE, 0 },
    };
    const char *found;
    size_t i;

    *shifted = 0;
    if ((found = strchr(lower, c)) != NULL && c != 0) {
        return letters[found - lower];
    }
    if ((found = strchr(upper, c)) != NULL && c != 0) {
        *shifted = 1;
        return letters[found - upper];
    }
    if ((found = strchr(digits, c)) != NULL && c != 0) {
        return digit_keys[found - digits];
    }
    for (i = 0; i < sizeof(punctuation) / sizeof(punctuation[0]); ++i) {
        if (punctuation[i].c == (char)c) {
            *shifted = punctuation[i].shift;
            return punctuation[i].key;
        }
    }
    return 0;
}

static void press(int key, int shifted)
{
    if (shifted) {
        emit(EV_KEY, KEY_LEFTSHIFT, 1);
        sync_report();
    }
    emit(EV_KEY, key, 1);
    sync_report();
    emit(EV_KEY, key, 0);
    sync_report();
    if (shifted) {
        emit(EV_KEY, KEY_LEFTSHIFT, 0);
        sync_report();
    }
}

int main(int argc, char **argv)
{
    const int width = 720, height = 1600;
    const char *what;
    struct uinput_user_dev dev;
    int typing;
    int i;

    if (argc < 3) {
        fprintf(stderr, "usage: vtouch tap X Y | vtouch drag X1 Y1 X2 Y2 [hold_ms] | vtouch type TEXT\n");
        return 2;
    }
    what = argv[1];
    typing = strcmp(what, "type") == 0;
    if (!typing && argc < 4) {
        fprintf(stderr, "usage: vtouch tap X Y | vtouch drag X1 Y1 X2 Y2 [hold_ms] | vtouch type TEXT\n");
        return 2;
    }

    fd = open("/dev/uinput", O_WRONLY);
    if (fd < 0) {
        perror("/dev/uinput");
        return 1;
    }

    ioctl(fd, UI_SET_EVBIT, EV_KEY);
    ioctl(fd, UI_SET_EVBIT, EV_SYN);
    memset(&dev, 0, sizeof(dev));
    dev.id.bustype = BUS_VIRTUAL;
    dev.id.vendor = 0x1234;
    dev.id.version = 1;

    if (typing) {
        /* Every key this can send has to be declared before the device
           exists, so the whole keyboard is claimed rather than working
           out which keys the text needs. */
        for (i = KEY_ESC; i <= KEY_COMPOSE; ++i) {
            ioctl(fd, UI_SET_KEYBIT, i);
        }
        snprintf(dev.name, UINPUT_MAX_NAME_SIZE, "dencla virtual keyboard");
        dev.id.product = 0x5679;
    } else {
        ioctl(fd, UI_SET_EVBIT, EV_ABS);
        ioctl(fd, UI_SET_KEYBIT, BTN_TOUCH);
        ioctl(fd, UI_SET_ABSBIT, ABS_X);
        ioctl(fd, UI_SET_ABSBIT, ABS_Y);
        ioctl(fd, UI_SET_ABSBIT, ABS_MT_SLOT);
        ioctl(fd, UI_SET_ABSBIT, ABS_MT_POSITION_X);
        ioctl(fd, UI_SET_ABSBIT, ABS_MT_POSITION_Y);
        ioctl(fd, UI_SET_ABSBIT, ABS_MT_TRACKING_ID);
        snprintf(dev.name, UINPUT_MAX_NAME_SIZE, "dencla virtual touch");
        dev.id.product = 0x5678;
        dev.absmax[ABS_X] = width - 1;
        dev.absmax[ABS_Y] = height - 1;
        dev.absmax[ABS_MT_POSITION_X] = width - 1;
        dev.absmax[ABS_MT_POSITION_Y] = height - 1;
        dev.absmax[ABS_MT_SLOT] = 9;
        dev.absmax[ABS_MT_TRACKING_ID] = 65535;
    }

    if (write(fd, &dev, sizeof(dev)) != sizeof(dev)) {
        perror("uinput_user_dev");
        return 1;
    }
    if (ioctl(fd, UI_DEV_CREATE) < 0) {
        perror("UI_DEV_CREATE");
        return 1;
    }
    /* udev has to see it and the compositor has to open it. */
    usleep(1200 * 1000);

    if (strcmp(what, "tap") == 0) {
        down(atoi(argv[2]), atoi(argv[3]));
        usleep(90 * 1000);
        up();
    } else if (strcmp(what, "drag") == 0 && argc >= 6) {
        const int x1 = atoi(argv[2]), y1 = atoi(argv[3]);
        const int x2 = atoi(argv[4]), y2 = atoi(argv[5]);
        const int hold = argc > 6 ? atoi(argv[6]) : 350;
        const int steps = 24;
        down(x1, y1);
        usleep(hold * 1000);
        for (i = 1; i <= steps; ++i) {
            at(x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps);
            sync_report();
            usleep(25 * 1000);
        }
        /* Held after the move too, not just before it: a screenshot of
           what a drag looks like mid-gesture has to be taken while the
           finger is still down. */
        usleep(hold * 1000);
        up();
    } else if (typing) {
        const char *text = argv[2];
        for (i = 0; text[i] != '\0'; ++i) {
            int shifted = 0;
            const int key = keycode_of((unsigned char)text[i], &shifted);
            if (key == 0) {
                fprintf(stderr, "no key for '%c', skipped\n", text[i]);
                continue;
            }
            press(key, shifted);
            /* Slow enough for the text field to keep up: a field that
               reformats as it goes (an address, a date) drops characters
               that arrive faster than it redraws. */
            usleep(40 * 1000);
        }
    } else {
        fprintf(stderr, "unknown gesture\n");
    }

    usleep(400 * 1000);
    ioctl(fd, UI_DEV_DESTROY);
    close(fd);
    return 0;
}
