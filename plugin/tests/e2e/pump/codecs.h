/* The codec struct of the Pump service, made with the generated CODEC macros over the functions of stream.pb.h. The host program gets a copy of this
   file with its prefix (h_pump_link). Include after the service header. */
static const pump_link_codecs g_codecs = {
    .struct_size = sizeof(pump_link_codecs),
    .codec_id = TPP_LINK_CODEC_PROTOBUF,
    .item = PUMP_LINK_ITEM_CODEC(one_enc, one_dec),
    .done = PUMP_LINK_DONE_CODEC(one_enc, one_dec),
    .pull_request = PUMP_LINK_PULL_REQUEST_CODEC(one_enc, one_dec),
};
