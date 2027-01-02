/*
 * SPDX-License-Identifier: Apache-2.0
 * Compatibility shim for Xiaomi libcamera_algoup_jni.xiaomi.so & libcamera_mianode_jni.xiaomi.so
 * on Android 16/17 libgui.so.
 */
__attribute__((visibility("default")))
void _ZN7android18BnProducerListener16onBufferDetachedEi(int slot) {
    (void)slot;
}
