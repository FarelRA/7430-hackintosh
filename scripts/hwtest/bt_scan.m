// Classic Bluetooth inquiry for a few seconds.
// usage: bt_scan [seconds]
#import <Foundation/Foundation.h>
#import <IOBluetooth/IOBluetooth.h>

@interface Scan : NSObject
@property (nonatomic, assign) int count;
@end

@implementation Scan
- (void)deviceInquiryDeviceFound:(IOBluetoothDeviceInquiry *)sender
                          device:(IOBluetoothDevice *)device {
    const char *name = device.name ? device.name.UTF8String : "";
    printf("btdev %s %s rssi=%d\n", device.addressString.UTF8String, name, device.RSSI);
    self.count++;
}
- (void)deviceInquiryComplete:(IOBluetoothDeviceInquiry *)sender
                        error:(IOReturn)error
                      aborted:(BOOL)aborted {
    printf("btscan complete error=0x%x count=%d\n", error, self.count);
}
@end

int main(int argc, char **argv) {
    @autoreleasepool {
        double seconds = argc > 1 ? atof(argv[1]) : 6.0;
        Scan *scan = [Scan new];
        IOBluetoothDeviceInquiry *inq = [IOBluetoothDeviceInquiry inquiryWithDelegate:scan];
        [inq setUpdateNewDeviceNames:YES];
        IOReturn r = [inq start];
        if (r != kIOReturnSuccess) {
            fprintf(stderr, "inquiry start 0x%x\n", r);
            return 1;
        }
        NSDate *end = [NSDate dateWithTimeIntervalSinceNow:seconds];
        while ([end timeIntervalSinceNow] > 0)
            [[NSRunLoop currentRunLoop] runMode:NSDefaultRunLoopMode
                                     beforeDate:[NSDate dateWithTimeIntervalSinceNow:0.1]];
        [inq stop];
        printf("btscan found %d\n", scan.count);
    }
    return 0;
}
