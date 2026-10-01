module _rsv_miter(input a, output _rsv_bad);
  wire _rsv_g_y, _rsv_i_y;
  not1 _rsv_gold(.a(a), .y(_rsv_g_y));
  rs_impl _rsv_gate(.a(a), .y(_rsv_i_y));
  assign _rsv_bad = (_rsv_g_y != _rsv_i_y);
endmodule
