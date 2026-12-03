// Inspect and set the default CoreAudio output/input device.
// usage: audio_route list
//        audio_route get-output
//        audio_route get-input
//        audio_route set-output <name substring>
//        audio_route set-input  <name substring>
#import <Foundation/Foundation.h>
#import <CoreAudio/CoreAudio.h>

static NSString *device_name(AudioDeviceID dev) {
    CFStringRef name = NULL;
    UInt32 size = sizeof(name);
    AudioObjectPropertyAddress addr = {
        kAudioDevicePropertyDeviceNameCFString,
        kAudioObjectPropertyScopeGlobal,
        kAudioObjectPropertyElementMain,
    };
    if (AudioObjectGetPropertyData(dev, &addr, 0, NULL, &size, &name) == noErr && name)
        return (__bridge_transfer NSString *)name;
    return @"";
}

static NSArray<NSNumber *> *all_devices(void) {
    AudioObjectPropertyAddress addr = {
        kAudioHardwarePropertyDevices,
        kAudioObjectPropertyScopeGlobal,
        kAudioObjectPropertyElementMain,
    };
    UInt32 size = 0;
    if (AudioObjectGetPropertyDataSize(kAudioObjectSystemObject, &addr, 0, NULL, &size) != noErr)
        return @[];
    UInt32 n = size / sizeof(AudioDeviceID);
    AudioDeviceID *ids = malloc(size);
    if (!ids) return @[];
    NSMutableArray *out = [NSMutableArray arrayWithCapacity:n];
    if (AudioObjectGetPropertyData(kAudioObjectSystemObject, &addr, 0, NULL, &size, ids) == noErr) {
        for (UInt32 i = 0; i < n; i++) [out addObject:@(ids[i])];
    }
    free(ids);
    return out;
}

static AudioDeviceID get_default(AudioObjectPropertySelector sel) {
    AudioDeviceID dev = kAudioObjectUnknown;
    UInt32 size = sizeof(dev);
    AudioObjectPropertyAddress addr = {sel, kAudioObjectPropertyScopeGlobal,
                                       kAudioObjectPropertyElementMain};
    AudioObjectGetPropertyData(kAudioObjectSystemObject, &addr, 0, NULL, &size, &dev);
    return dev;
}

static int set_default(AudioObjectPropertySelector sel, const char *needle) {
    NSString *want = [NSString stringWithUTF8String:needle];
    AudioObjectPropertyScope scope = (sel == kAudioHardwarePropertyDefaultInputDevice)
        ? kAudioDevicePropertyScopeInput : kAudioDevicePropertyScopeOutput;
    for (NSNumber *num in all_devices()) {
        AudioDeviceID dev = (AudioDeviceID)num.unsignedIntValue;
        AudioObjectPropertyAddress streams = {kAudioDevicePropertyStreams, scope,
                                              kAudioObjectPropertyElementMain};
        UInt32 stream_size = 0;
        if (AudioObjectGetPropertyDataSize(dev, &streams, 0, NULL, &stream_size) != noErr ||
            stream_size == 0)
            continue;
        NSString *name = device_name(dev);
        if ([name rangeOfString:want options:NSCaseInsensitiveSearch].location != NSNotFound) {
            UInt32 size = sizeof(dev);
            AudioObjectPropertyAddress addr = {sel, kAudioObjectPropertyScopeGlobal,
                                               kAudioObjectPropertyElementMain};
            OSStatus st = AudioObjectSetPropertyData(kAudioObjectSystemObject, &addr,
                                                     0, NULL, size, &dev);
            if (st == noErr) {
                printf("%s -> %s (%u)\n", needle, name.UTF8String, dev);
                return 0;
            }
            fprintf(stderr, "set failed: %d\n", (int)st);
            return 1;
        }
    }
    fprintf(stderr, "no device matching '%s'\n", needle);
    return 1;
}

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc < 2) {
            fprintf(stderr, "usage: %s list|get-output|get-input|set-output|set-input [name]\n", argv[0]);
            return 2;
        }
        NSString *cmd = [NSString stringWithUTF8String:argv[1]];
        if ([cmd isEqualToString:@"list"]) {
            for (NSNumber *num in all_devices()) {
                AudioDeviceID dev = (AudioDeviceID)num.unsignedIntValue;
                printf("%u\t%s\n", dev, device_name(dev).UTF8String);
            }
            return 0;
        }
        if ([cmd isEqualToString:@"get-output"]) {
            printf("%s\n", device_name(get_default(kAudioHardwarePropertyDefaultOutputDevice)).UTF8String);
            return 0;
        }
        if ([cmd isEqualToString:@"get-input"]) {
            printf("%s\n", device_name(get_default(kAudioHardwarePropertyDefaultInputDevice)).UTF8String);
            return 0;
        }
        if ([cmd isEqualToString:@"set-output"] && argc > 2)
            return set_default(kAudioHardwarePropertyDefaultOutputDevice, argv[2]);
        if ([cmd isEqualToString:@"set-input"] && argc > 2)
            return set_default(kAudioHardwarePropertyDefaultInputDevice, argv[2]);
        fprintf(stderr, "bad command\n");
        return 2;
    }
}
