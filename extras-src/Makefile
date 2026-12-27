ifdef PS5_PAYLOAD_SDK
    include $(PS5_PAYLOAD_SDK)/toolchain/prospero.mk
else
    $(error PS5_PAYLOAD_SDK is undefined)
endif

CFLAGS := -O2 -Wall -Wextra -Werror
LDADD  := -lSceRegMgr -lSceUserService

ELFS := rp_reg_inspect.elf rp_fg_activate_v4.elf rp_pin_notify.elf

all: $(ELFS)

rp_pin_notify.elf: rp_pin_notify.c common_reg.h
	$(CC) $(CFLAGS) -o $@ $< $(LDADD) -lSceRemoteplay

%.elf: %.c common_reg.h
	$(CC) $(CFLAGS) -o $@ $< $(LDADD)

clean:
	rm -f $(ELFS)
