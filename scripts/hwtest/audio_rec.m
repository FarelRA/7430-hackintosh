// Record a short sample from the default input device.
// usage: audio_rec <path> <seconds>
#import <Foundation/Foundation.h>
#import <AVFoundation/AVFoundation.h>

int main(int argc, char **argv) {
    @autoreleasepool {
        NSString *path = argc > 1 ? [NSString stringWithUTF8String:argv[1]]
                                   : @"/tmp/hwtest-mic.wav";
        double seconds = argc > 2 ? atof(argv[2]) : 2.0;

        AVAuthorizationStatus auth = [AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeAudio];
        if (auth == AVAuthorizationStatusDenied || auth == AVAuthorizationStatusRestricted) {
            fprintf(stderr, "microphone access denied\n");
            return 2;
        }
        if (auth == AVAuthorizationStatusNotDetermined) {
            __block BOOL done = NO;
            __block BOOL granted = NO;
            [AVCaptureDevice requestAccessForMediaType:AVMediaTypeAudio
                                     completionHandler:^(BOOL ok) { granted = ok; done = YES; }];
            NSDate *end = [NSDate dateWithTimeIntervalSinceNow:10];
            while (!done && [end timeIntervalSinceNow] > 0)
                [[NSRunLoop currentRunLoop] runMode:NSDefaultRunLoopMode
                                         beforeDate:[NSDate dateWithTimeIntervalSinceNow:0.1]];
            if (!granted) { fprintf(stderr, "microphone access not granted\n"); return 2; }
        }

        NSError *err = nil;
        NSDictionary *settings = @{
            AVFormatIDKey: @(kAudioFormatLinearPCM),
            AVSampleRateKey: @44100,
            AVNumberOfChannelsKey: @1,
            AVLinearPCMBitDepthKey: @16,
            AVLinearPCMIsFloatKey: @NO,
            AVLinearPCMIsBigEndianKey: @NO,
        };
        AVAudioRecorder *rec = [[AVAudioRecorder alloc]
            initWithURL:[NSURL fileURLWithPath:path] settings:settings error:&err];
        if (!rec) {
            fprintf(stderr, "recorder: %s\n", err.localizedDescription.UTF8String);
            return 1;
        }
        [rec prepareToRecord];
        if (![rec recordForDuration:seconds]) {
            fprintf(stderr, "record failed\n");
            return 1;
        }
        NSDate *end = [NSDate dateWithTimeIntervalSinceNow:seconds + 1.0];
        while ([end timeIntervalSinceNow] > 0) {
            [[NSRunLoop currentRunLoop] runMode:NSDefaultRunLoopMode
                                     beforeDate:[NSDate dateWithTimeIntervalSinceNow:0.1]];
            if (!rec.recording) break;
        }
        [rec stop];
        printf("recorded %s\n", path.UTF8String);
    }
    return 0;
}
